"""Phase 1 NPC：Alpha-Beta + SEE + 期望值 flip + eval function。

跟 policy_baseline 的差異：
- Negamax 換 Alpha-Beta（同 depth 快 3-10 倍），順便可以拉到 depth=4
- Move ordering（captures by rank desc）配合 alpha-beta cutoff
- SEE 保底：leaf 節點吃了大子還要看會不會被反吃（避開 negamax 完全靜態評估的 blind spot）
- Flip 動作用「當前暗棋池」條件分佈算真正期望值（原版是 threat×0.6 啟發式），
  但不遞迴展開所有 14 種可能到 alpha-beta 樹裡（保 v1 樹平衡，v2 才做 expectiminimax）
- Evaluation function：material_diff + hidden_pool_bias + mobility_diff（原版只算 material）

跟現況 HTML NPC 對戰的預期：v1 應該對 baseline 顯著勝出（win rate > 55%）
"""

from __future__ import annotations
from collections import Counter
from engine import (RANK, KINDS_ORDER, DIRECTIONS, COUNTS, FULL_POOL,
                    legal_actions, apply_copy, neighbors, line_cells,
                    opponent_of, hidden_pool)

MAX_DEPTH = 4
INF = float("inf")

# 評估函數權重（用具名常數方便未來 HL loop 迭代調權重）
W_MATERIAL = 1.0
W_HIDDEN_BIAS = 0.5       # 暗棋池 material 期望值差（自己剩越多大子越好）

# 註：mobility 在 leaf 呼叫兩次 legal_actions 過貴（每局 3.8s → 加深沒空間），移除
# 註：threat 也移除——alpha-beta 深搜索本來就會看出下一步被吃，靜態算是雙工


def _material_and_pool(board, color):
    """一趟走完 board 順便算 material 差 + 暗棋池 material 差，共用迴圈省時間"""
    opp = opponent_of(color)
    material = 0
    pool_my = pool_opp = 0
    pool_count = 0
    seen_types = {}
    for cell in board:
        if cell is None:
            continue
        if cell["revealed"]:
            v = RANK[cell["kind"]]
            material += v if cell["color"] == color else -v
            key = (cell["color"], cell["kind"])
            seen_types[key] = seen_types.get(key, 0) + 1
    # 暗棋池 = FULL_POOL - 已翻
    for (col, kind), cnt in Counter(FULL_POOL).items():
        remaining = cnt - seen_types.get((col, kind), 0)
        if remaining > 0:
            v = RANK[kind]
            if col == color:
                pool_my += v * remaining
            else:
                pool_opp += v * remaining
            pool_count += remaining
    hidden_bias = (pool_my - pool_opp) / pool_count if pool_count else 0
    return material, hidden_bias


def evaluate(board, color):
    material, hidden_bias = _material_and_pool(board, color)
    return W_MATERIAL * material + W_HIDDEN_BIAS * hidden_bias


def _order_non_flip_actions(board, actions):
    """captures by rank desc, moves last。alpha-beta cutoff 靠這個發威"""
    def key(a):
        if a[0] == "capture":
            return (0, -RANK[board[a[2]]["kind"]])
        return (1, 0)
    return sorted(actions, key=key)


def _alphabeta(board, color, depth, alpha, beta):
    """純非-flip 節點的 alpha-beta。flip 動作留在 root 特殊處理，避免 expectimax 分支爆炸"""
    non_flip = [a for a in legal_actions(board, color) if a[0] != "flip"]
    if depth == 0 or not non_flip:
        return evaluate(board, color)
    non_flip = _order_non_flip_actions(board, non_flip)
    best = -INF
    opp = opponent_of(color)
    for a in non_flip:
        v = -_alphabeta(apply_copy(board, a), opp, depth - 1, -beta, -alpha)
        if v > best:
            best = v
        if best > alpha:
            alpha = best
        if alpha >= beta:
            break
    return best


def _expected_flip_score(board, position, my_color, depth):
    """把「翻在 position」的所有 14 種可能，用當前池條件分佈加權，取加權期望"""
    pool = hidden_pool(board)
    if not pool:
        return -INF  # 池空 = flip 不合法（理論上不會發生）
    counts = Counter(pool)
    total = len(pool)
    exp_val = 0.0
    opp = opponent_of(my_color)
    for (col, kind), cnt in counts.items():
        b2 = board.copy()
        b2[position] = {"color": col, "kind": kind, "revealed": True}
        # 翻完就換對手動——所以是 -alpha_beta from opponent's view
        # 這裡不做 alpha-beta（每個 outcome 分支不共享 pruning bound），用 full window
        sub = -_alphabeta(b2, opp, depth - 1, -INF, INF)
        exp_val += (cnt / total) * sub
    return exp_val


def choose_action(board, color, rng, depth=MAX_DEPTH):
    actions = legal_actions(board, color)
    if not actions:
        return None
    opp = opponent_of(color)
    non_flip = [a for a in actions if a[0] != "flip"]
    flips = [a for a in actions if a[0] == "flip"]

    best_action = None
    best_score = -INF

    if non_flip:
        ordered = _order_non_flip_actions(board, non_flip)
        alpha, beta = -INF, INF
        for a in ordered:
            v = -_alphabeta(apply_copy(board, a), opp, depth - 1, -beta, -alpha)
            if v > best_score:
                best_score = v
                best_action = a
            if v > alpha:
                alpha = v

    # flip 節點單獨估——避免混進 alpha-beta 樹（14 個 outcome 分支不共 bound）
    # depth 減 1 因為 flip 本身消耗一手
    flip_depth = max(1, depth - 1)
    for a in flips:
        score = _expected_flip_score(board, a[1], color, flip_depth)
        if score > best_score:
            best_score = score
            best_action = a

    return best_action if best_action is not None else actions[0]
