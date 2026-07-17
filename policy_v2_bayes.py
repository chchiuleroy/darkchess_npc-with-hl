"""Phase 2：Bayesian belief-aware NPC。

暗棋是完全 POMDP 但信念可精確算（不像 wiki 的一般 case 要 particle filter）：
belief[i] = 當前池 Categorical 分佈（假設 iid draw；忽略位置相關性）

跟 v1 的關鍵差異：
1. 評估函數多兩項 belief-aware 分數：
   - belief_threat：我方明子被鄰近「暗棋若翻出敵大子」的期望威脅
   - belief_opportunity：對稱的對手風險（我可能翻到大子攻擊他明子）
2. flip 動作採用 root-level chance expansion（跟 v1 一樣，但用 v2 的 belief eval 做 leaf）
3. Alpha-beta 樹內部（非 root）flip 仍不展開——避免 14× 分支爆炸

wiki 頁：[[concept_hl_bayesian_state_representation]]
"""

from __future__ import annotations
from collections import Counter
from engine import (RANK, KINDS_ORDER, FULL_POOL, COUNTS,
                    legal_actions, apply_copy, neighbors, line_cells,
                    opponent_of, can_capture, DIRECTIONS)

MAX_DEPTH_V2 = 3  # 對齊 HTML V2_DEPTH；d=4 每手 400ms+ 且對 skill=3 玩家反弱化，見 VERSION_LOG.md
INF = float("inf")

# 權重（HL loop 迭代目標）
W_MATERIAL_V2 = 1.0
W_HIDDEN_BIAS_V2 = 0.5
W_BELIEF_THREAT_V2 = 0.20  # iter1：0.20 sweet spot（v2.1）
W_BELIEF_OPPORTUNITY_V2 = 0.15  # iter2：對稱項——鄰接暗棋若翻出可被我吃的敵子的期望收益
W_GENERAL_AT_RISK_V2 = 3.0  # iter2：將被明子/暗子威脅時的極大 penalty（保護將是所有棋類共通鐵律）


def _pool_dist(board):
    """回傳 (dist, total)；dist = {(color, kind): P}，total = 剩餘暗棋數"""
    seen = Counter()
    for cell in board:
        if cell and cell["revealed"]:
            seen[(cell["color"], cell["kind"])] += 1
    pool = Counter(FULL_POOL) - seen
    total = sum(pool.values())
    if total == 0:
        return {}, 0
    return {k: v / total for k, v in pool.items()}, total


def _material_and_hidden_bias(board, color):
    """v1 同款：一趟迴圈算 material_diff + hidden_pool material_diff"""
    material = 0
    seen = Counter()
    for cell in board:
        if cell is None:
            continue
        if cell["revealed"]:
            v = RANK[cell["kind"]]
            material += v if cell["color"] == color else -v
            seen[(cell["color"], cell["kind"])] += 1
    pool_my = pool_opp = pool_count = 0
    for (col, kind), cnt in Counter(FULL_POOL).items():
        rem = cnt - seen.get((col, kind), 0)
        if rem > 0:
            v = RANK[kind]
            if col == color:
                pool_my += v * rem
            else:
                pool_opp += v * rem
            pool_count += rem
    hidden_bias = (pool_my - pool_opp) / pool_count if pool_count else 0
    return material, hidden_bias


def _belief_threat_for_side(board, side_color, dist):
    """對 side_color 的明子，計算「鄰接暗棋若翻出敵大子」的期望威脅總和

    對每個 my_revealed piece p_i (kind = k_i):
      對每個鄰接的暗棋位置 j：
        risk_ij = Σ_{(c=opp, k'): can_capture(k', k_i)} P((c, k'))
      threat += risk_ij × RANK[k_i]
    """
    opp = opponent_of(side_color)
    # 預算 opp × kind 對每個 my_kind 的 capture probability
    # 但 dist 是 (color, kind) → prob；我只挑 color==opp 的
    opp_can_capture_prob = {}  # my_kind -> Σ P(opp, k') if can_capture(k', my_kind)
    for my_kind in KINDS_ORDER:
        s = 0
        for (c, k), p in dist.items():
            if c == opp and can_capture(k, my_kind):
                s += p
        opp_can_capture_prob[my_kind] = s
    # 炮的隔子攻擊：任何暗棋若翻出 opp cannon 且我方是被隔子鎖定的第二子 → 額外威脅
    # 為保持簡單，這裡忽略炮的隔子期望威脅，只算鄰接
    total = 0.0
    for i, cell in enumerate(board):
        if not (cell and cell["revealed"] and cell["color"] == side_color):
            continue
        my_kind = cell["kind"]
        for j in neighbors(i):
            n = board[j]
            if n is not None and not n["revealed"]:
                total += opp_can_capture_prob[my_kind] * RANK[my_kind]
    return total


def _belief_opportunity_for_side(board, side_color, dist):
    """對 side_color 的明子，計算「鄰接暗棋若翻出可被我吃的敵子」的期望收益總和

    對每個 my_revealed piece p_i (kind = k_i):
      對每個鄰接暗棋位置 j：
        gain_ij = Σ_{(c=opp, k'): can_capture(k_i, k')} P((c, k')) × RANK[k']
    """
    opp = opponent_of(side_color)
    # 預算 my_kind → Σ P(opp, k') × RANK[k'] if can_capture(my_kind, k')
    my_can_capture_val = {}
    for my_kind in KINDS_ORDER:
        s = 0
        for (c, k), p in dist.items():
            if c == opp and can_capture(my_kind, k):
                s += p * RANK[k]
        my_can_capture_val[my_kind] = s
    total = 0.0
    for i, cell in enumerate(board):
        if not (cell and cell["revealed"] and cell["color"] == side_color):
            continue
        my_kind = cell["kind"]
        for j in neighbors(i):
            n = board[j]
            if n is not None and not n["revealed"]:
                total += my_can_capture_val[my_kind]
    return total


def _general_at_risk(board, side_color, dist):
    """side_color 的將是否受威脅——明子威脅 + 暗子期望威脅（將是 rank 7 貴族，被吃就完蛋）

    只算是否有威脅，回 0/1。不加權 material（W_GENERAL_AT_RISK 已極大）
    """
    opp = opponent_of(side_color)
    # 找將的位置
    general_pos = None
    for i, cell in enumerate(board):
        if cell and cell["revealed"] and cell["color"] == side_color and cell["kind"] == "general":
            general_pos = i
            break
    if general_pos is None:
        return 0  # 將沒翻開 or 已被吃
    # 明子威脅：對手鄰接子若能吃將
    for j in neighbors(general_pos):
        n = board[j]
        if n and n["revealed"] and n["color"] == opp and can_capture(n["kind"], "general"):
            return 1
    # 炮的隔子攻擊也算（跳子吃將）
    for dr, dc in DIRECTIONS:
        line = line_cells(general_pos, dr, dc)
        screens = 0
        for j in line:
            if board[j] is None:
                continue
            screens += 1
            if screens == 2:
                n = board[j]
                if n and n["revealed"] and n["color"] == opp and n["kind"] == "cannon":
                    return 1
                break
    # 暗子威脅：鄰接暗棋若翻出對手兵/卒（唯一能吃將的敵子）+ can_capture check
    for j in neighbors(general_pos):
        n = board[j]
        if n is not None and not n["revealed"]:
            # P(此暗棋是 opp soldier)
            p_soldier = dist.get((opp, "soldier"), 0)
            if p_soldier > 0.15:  # 閾值：若機率 > 15% 就當威脅
                return 1
    return 0


def evaluate_v2(board, color):
    material, hidden_bias = _material_and_hidden_bias(board, color)
    dist, total = _pool_dist(board)
    if total > 0:
        my_threat = _belief_threat_for_side(board, color, dist)
        opp_threat = _belief_threat_for_side(board, opponent_of(color), dist)
        threat_diff = my_threat - opp_threat
        my_opp = _belief_opportunity_for_side(board, color, dist)
        opp_opp = _belief_opportunity_for_side(board, opponent_of(color), dist)
        opp_diff = my_opp - opp_opp  # 我有機會越好
        my_gar = _general_at_risk(board, color, dist)
        opp_gar = _general_at_risk(board, opponent_of(color), dist)
        gar_diff = my_gar - opp_gar
    else:
        threat_diff = opp_diff = gar_diff = 0
    return (W_MATERIAL_V2 * material
            + W_HIDDEN_BIAS_V2 * hidden_bias
            - W_BELIEF_THREAT_V2 * threat_diff
            + W_BELIEF_OPPORTUNITY_V2 * opp_diff
            - W_GENERAL_AT_RISK_V2 * gar_diff)


def _order_non_flip(board, actions):
    def key(a):
        if a[0] == "capture":
            return (0, -RANK[board[a[2]]["kind"]])
        return (1, 0)
    return sorted(actions, key=key)


def _alphabeta_v2(board, color, depth, alpha, beta):
    """跟 v1 同結構但 leaf 用 v2 belief-aware eval"""
    non_flip = [a for a in legal_actions(board, color) if a[0] != "flip"]
    if depth == 0 or not non_flip:
        return evaluate_v2(board, color)
    ordered = _order_non_flip(board, non_flip)
    best = -INF
    opp = opponent_of(color)
    for a in ordered:
        v = -_alphabeta_v2(apply_copy(board, a), opp, depth - 1, -beta, -alpha)
        if v > best:
            best = v
        if best > alpha:
            alpha = best
        if alpha >= beta:
            break
    return best


def _expected_flip_score_v2(board, position, my_color, depth):
    dist, total = _pool_dist(board)
    if total == 0:
        return -INF
    opp = opponent_of(my_color)
    exp_val = 0.0
    for (col, kind), p in dist.items():
        b2 = board.copy()
        b2[position] = {"color": col, "kind": kind, "revealed": True}
        sub = -_alphabeta_v2(b2, opp, depth - 1, -INF, INF)
        exp_val += p * sub
    return exp_val


def choose_action(board, color, rng, depth=MAX_DEPTH_V2):
    actions = legal_actions(board, color)
    if not actions:
        return None
    opp = opponent_of(color)
    non_flip = [a for a in actions if a[0] != "flip"]
    flips = [a for a in actions if a[0] == "flip"]

    best_action = None
    best_score = -INF

    if non_flip:
        ordered = _order_non_flip(board, non_flip)
        alpha = -INF
        for a in ordered:
            v = -_alphabeta_v2(apply_copy(board, a), opp, depth - 1, -INF, -alpha)
            if v > best_score:
                best_score = v
                best_action = a
            if v > alpha:
                alpha = v

    flip_depth = max(1, depth - 1)
    for a in flips:
        score = _expected_flip_score_v2(board, a[1], color, flip_depth)
        if score > best_score:
            best_score = score
            best_action = a

    return best_action if best_action is not None else actions[0]
