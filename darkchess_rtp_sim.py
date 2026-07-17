"""象棋暗棋博弈版 RTP 蒙地卡羅模擬。

規則假設（供調參起跑，非正式定案）：
- 玩家 vs 電腦對手，對手不計入金流，純粹提供對局（無雙人對戰）
- 對手固定用最難的 skill=5（SKILL_LABELS 仍保留給未來想比較難度時用，但預設不跑分級表）
- 玩家永遠先手；陣營（紅/黑）由玩家第一次翻棋翻到的顏色決定，不是固定紅方
  （查證過的真實暗棋規則：先手方第一手翻出什麼顏色，那顏色就是他的陣營）
- 翻棋倒數：暗棋還沒翻完前，任一方「自己」連續 flip_timeout_plies 個回合都沒翻棋（吃子不算）
  → 跳出「是否要繼續」提示（代表 30 秒思考時間；秒數→回合數是估的，需 Roy 確認）
- 移動倒數：暗棋全部翻完後，任一方「自己」連續 move_timeout_plies 個回合都沒動作（移動或吃子皆算）
  → 跳出「是否要繼續」提示（代表 1 分鐘；沿用 30秒≈8回合的比例換算成 16 回合，同樣是估的）
- 以上兩個「跳出提示」是真人互動的 UX 行為，電腦對電腦的模擬裡沒有「發呆」這回事，
  不會真的被詢問、也不影響輸贏或金流；模擬只記錄「有沒有踩到門檻」的比例供參考
- 移動規則：除炮外所有子只能走到相鄰空格；炮平時移動同其他子，
  吃子需隔任意一子（不分明暗）跳吃一直線上第一個「明」敵子，不限大小，不連續吃
  （不採用部分公園規則的「連續隔子連吃」變體）
- 大小順序 兵/卒 < 炮/包 < 傌/馬 < 俥/車 < 相/象 < 仕/士 < 帥/將，
  同階可互吃，兵卒可反吃帥將，帥將不可吃兵卒（唯一例外）
- 和局判定：連續 draw_limit 步「雙方都沒有翻棋或吃子」視為和局
  （官方規則對此步數眾說紛紜，暗棋研究院/park rules 有 40~50 步等不同版本，
  這裡用可調參數，不採用「長捉 5 次判負」等更複雜規則）
- 金流只記玩家這一側：
    翻棋 → 花費 flip_cost
    吃子 → 依「被吃棋子」的等級拿 capture_reward
    新開一局 → 花費 new_game_cost
    贏 → 加 win_bonus；輸 → 額外扣 lose_penalty；和 → 加 draw_bonus
  RTP = 玩家總拿到的錢 / 玩家總花的錢
"""

import numpy as np

ROWS, COLS = 8, 4
KINDS_ORDER = ["soldier", "cannon", "horse", "chariot", "elephant", "advisor", "general"]
RANK = {k: i + 1 for i, k in enumerate(KINDS_ORDER)}
COUNTS = {"general": 1, "advisor": 2, "elephant": 2, "chariot": 2, "horse": 2, "cannon": 2, "soldier": 5}
DIRECTIONS = [(-1, 0), (1, 0), (0, -1), (0, 1)]


def idx(r, c):
    return r * COLS + c


def neighbors(i):
    r, c = divmod(i, COLS)
    out = []
    if r > 0:
        out.append(idx(r - 1, c))
    if r < ROWS - 1:
        out.append(idx(r + 1, c))
    if c > 0:
        out.append(idx(r, c - 1))
    if c < COLS - 1:
        out.append(idx(r, c + 1))
    return out


def line_cells(i, dr, dc):
    r, c = divmod(i, COLS)
    r += dr
    c += dc
    out = []
    while 0 <= r < ROWS and 0 <= c < COLS:
        out.append(idx(r, c))
        r += dr
        c += dc
    return out


def can_capture(attacker_kind, defender_kind):
    if attacker_kind == "soldier" and defender_kind == "general":
        return True
    if attacker_kind == "general" and defender_kind == "soldier":
        return False
    return RANK[attacker_kind] >= RANK[defender_kind]


def legal_actions(board, color):
    actions = []
    for i, cell in enumerate(board):
        if cell is not None and not cell["revealed"]:
            actions.append(("flip", i, None))

    for i, cell in enumerate(board):
        if cell is None or not cell["revealed"] or cell["color"] != color:
            continue
        kind = cell["kind"]
        if kind == "cannon":
            for j in neighbors(i):
                if board[j] is None:
                    actions.append(("move", i, j))
            for dr, dc in DIRECTIONS:
                screen_found = False
                for j in line_cells(i, dr, dc):
                    if not screen_found:
                        if board[j] is not None:
                            screen_found = True
                        continue
                    if board[j] is not None:
                        tgt = board[j]
                        if tgt["revealed"] and tgt["color"] != color:
                            actions.append(("capture", i, j))
                        break
        else:
            for j in neighbors(i):
                tgt = board[j]
                if tgt is None:
                    actions.append(("move", i, j))
                elif tgt["revealed"] and tgt["color"] != color and can_capture(kind, tgt["kind"]):
                    actions.append(("capture", i, j))
    return actions


def apply_action(board, action):
    kind, src, dst = action
    if kind == "flip":
        board[src]["revealed"] = True
        return {"type": "flip"}
    if kind == "move":
        board[dst] = board[src]
        board[src] = None
        return {"type": "move"}
    captured = board[dst]
    board[dst] = board[src]
    board[src] = None
    return {"type": "capture", "captured_kind": captured["kind"]}


def opponent_of(color):
    return "black" if color == "red" else "red"


def is_threatened(board, square, by_color):
    return any(a[0] == "capture" and a[2] == square for a in legal_actions(board, by_color))


def apply_copy(board, action):
    # HTML 版的 negamax 遞迴會反覆呼叫 apply_copy；shallow copy 對 flip 動作會 mutate
    # 原始 board 內同一顆 dict，改成 slot-level replace 才安全。move/capture 只動 slot 不動 dict，
    # 舊寫法沒踩雷純屬運氣，port skill=5 negamax 之前先根治。
    board2 = board.copy()
    kind, src, dst = action
    if kind == "flip":
        board2[src] = {**board2[src], "revealed": True}
    elif kind == "move":
        board2[dst] = board2[src]
        board2[src] = None
    else:  # capture
        board2[dst] = board2[src]
        board2[src] = None
    return board2


SKILL_LABELS = {
    1: "隨機亂走",
    2: "新手（能吃就吃，不挑大小）",
    3: "一般玩家（吃最大子，其餘隨機）",
    4: "熟手（吃最大子＋移動避開會被反吃的格子）",
    5: "高手（3-ply negamax + flip 啟發式，對齊 HTML 現況 NPC）",
}


def capture_value(board, action):
    return RANK[board[action[2]]["kind"]] if action[0] == "capture" else 0


def best_response_value(board, by_color):
    """by_color 這方在這個盤面上，下一手能吃到的最大棋子等級（沒有能吃的就是 0）"""
    captures = [a for a in legal_actions(board, by_color) if a[0] == "capture"]
    if not captures:
        return 0
    return max(RANK[board[a[2]]["kind"]] for a in captures)


def net_value_2ply(board, color, action, opp):
    """這步的淨材料價值：自己這步吃到的 - 對手下一步能咬回的最大值"""
    gain = capture_value(board, action)
    board2 = apply_copy(board, action)
    counter = best_response_value(board2, opp)
    return gain - counter


def choose_action(board, color, rng, skill=3):
    actions = legal_actions(board, color)
    captures = [a for a in actions if a[0] == "capture"]
    flips = [a for a in actions if a[0] == "flip"]
    moves = [a for a in actions if a[0] == "move"]
    opp = opponent_of(color)

    if skill == 1:
        return actions[rng.integers(len(actions))]

    if skill == 2:
        if captures:
            return captures[rng.integers(len(captures))]
        if flips:
            return flips[rng.integers(len(flips))]
        return moves[rng.integers(len(moves))]

    if skill == 3:
        if captures:
            return max(captures, key=lambda a: RANK[board[a[2]]["kind"]])
        if flips:
            return flips[rng.integers(len(flips))]
        return moves[rng.integers(len(moves))]

    if skill == 4:
        if captures:
            return max(captures, key=lambda a: RANK[board[a[2]]["kind"]])
        if flips:
            return flips[rng.integers(len(flips))]
        safe = [a for a in moves if not is_threatened(apply_copy(board, a), a[2], opp)]
        pool = safe if safe else moves
        return pool[rng.integers(len(pool))]

    # skill == 5：對齊 HTML 現況 NPC 的 3-ply negamax + flip 啟發式（不做 flip 分支遞迴）
    return _choose_negamax_flipheur(board, color, rng)


AI_SEARCH_DEPTH = 3  # 我方 → 對手 → 我方


def _capture_gain(board, action):
    return RANK[board[action[2]]["kind"]] if action[0] == "capture" else 0


def _negamax(board, color, depth):
    """以 color 視角，從此步開始能拿到的淨吃子分數。忽略 flip 分支（暗棋期望值遞迴太貴）"""
    if depth == 0:
        return 0
    actions = [a for a in legal_actions(board, color) if a[0] != "flip"]
    if not actions:
        return 0
    opp = opponent_of(color)
    best = -float("inf")
    for a in actions:
        gain = _capture_gain(board, a)
        value = gain - _negamax(apply_copy(board, a), opp, depth - 1)
        if value > best:
            best = value
    return 0 if best == -float("inf") else best


def _flip_heuristic(board, position, my_color, rng):
    """翻在這格的期望風險/收益。只看鄰接關係 + 炮的隔子攻擊，不 marginalize 暗棋池"""
    opp = opponent_of(my_color)
    worst_threat = 0
    friendly_support = 0

    for j in neighbors(position):
        cell = board[j]
        if cell is None or not cell["revealed"]:
            continue
        if cell["color"] == opp:
            worst_threat = max(worst_threat, RANK[cell["kind"]])
        else:
            friendly_support += 1

    for dr, dc in DIRECTIONS:
        line = line_cells(position, dr, dc)
        screens = 0
        for j in line:
            if board[j] is None:
                continue
            screens += 1
            if screens == 2:
                cell = board[j]
                if cell and cell["revealed"] and cell["color"] == opp and cell["kind"] == "cannon":
                    worst_threat = max(worst_threat, RANK["cannon"])
                break

    threat_penalty = -worst_threat * 0.6
    support_bonus = friendly_support * 0.4
    noise = (rng.random() - 0.5) * 0.2  # 對齊 HTML 的 tie-break 抖動
    return threat_penalty + support_bonus + noise


def _score_action(board, color, action, opp, rng):
    if action[0] == "flip":
        return _flip_heuristic(board, action[1], color, rng)
    gain = _capture_gain(board, action)
    follow_up = _negamax(apply_copy(board, action), opp, AI_SEARCH_DEPTH - 1)
    return gain - follow_up


def _choose_negamax_flipheur(board, color, rng):
    actions = legal_actions(board, color)
    if not actions:
        return None
    opp = opponent_of(color)
    best = actions[0]
    best_score = -float("inf")
    for a in actions:
        s = _score_action(board, color, a, opp, rng)
        if s > best_score:
            best_score = s
            best = a
    return best


def new_board(rng):
    pieces = []
    for color in ("red", "black"):
        for kind, cnt in COUNTS.items():
            for _ in range(cnt):
                pieces.append({"color": color, "kind": kind, "revealed": False})
    order = rng.permutation(len(pieces))
    return [pieces[k] for k in order]


def simulate_one_game(params, rng, player_skill=3, opponent_skill=5):
    board = new_board(rng)
    wagered = params["new_game_cost"]
    payout = 0.0
    turn = "red"  # 起始佔位值，實際陣營由玩家第一次翻棋的結果決定
    player_color = None  # 未定，翻開第一顆棋子才知道
    no_progress = 0
    no_flip_streak = {"red": 0, "black": 0}
    no_move_streak = {"red": 0, "black": 0}
    player_checkpoint_hit = False  # 玩家這局有沒有至少踩到一次「是否要繼續」門檻
    winner = "draw"  # max_plies 安全上限保護，避免規則邊界情況卡死無限迴圈

    def is_player_turn():
        return True if player_color is None else turn == player_color  # 陣營未定前一定是玩家的第一手

    def skill_for(t):
        if player_color is None:
            return player_skill
        return player_skill if t == player_color else opponent_skill

    for _ in range(params["max_plies"]):
        acts = legal_actions(board, turn)
        if not acts:
            winner = opponent_of(turn)
            break
        action = choose_action(board, turn, rng, skill_for(turn))
        result = apply_action(board, action)

        if action[0] == "flip" and player_color is None:
            player_color = board[action[1]]["color"]  # 翻開結果決定玩家陣營（查證過的真實規則）
            turn = player_color  # 校正起始佔位值

        progressed = result["type"] in ("flip", "capture")
        prospective_no_progress = 0 if progressed else no_progress + 1
        triggers_draw = prospective_no_progress >= params["draw_limit"]

        if is_player_turn():
            if result["type"] == "flip":
                wagered += params["flip_cost"]
            elif result["type"] == "capture":
                payout += params["capture_reward"][result["captured_kind"]]
            elif not triggers_draw:  # 這步剛好湊滿和局門檻＝已經和局，不收這步移動費
                wagered += params["move_cost"]
        no_progress = prospective_no_progress

        if triggers_draw:
            winner = "draw"
            break

        any_hidden = any(cell is not None and not cell["revealed"] for cell in board)
        if any_hidden:
            no_flip_streak[turn] = 0 if result["type"] == "flip" else no_flip_streak[turn] + 1
            if is_player_turn() and no_flip_streak[turn] >= params["flip_timeout_plies"]:
                player_checkpoint_hit = True  # 跳出「是否要繼續」，模擬中不影響勝負
        else:
            no_move_streak[turn] = 0 if result["type"] in ("move", "capture") else no_move_streak[turn] + 1
            if is_player_turn() and no_move_streak[turn] >= params["move_timeout_plies"]:
                player_checkpoint_hit = True  # 跳出「是否要繼續」，模擬中不影響勝負

        turn = opponent_of(turn)

    if winner == "draw":
        payout += params["draw_bonus"]
        outcome = "draw"
    elif winner == player_color:
        payout += params["win_bonus"]
        outcome = "win"
    else:
        wagered += params["lose_penalty"]
        outcome = "lose"

    return wagered, payout, outcome, player_checkpoint_hit


def run_monte_carlo(n_games, params, rng, player_skill=3, opponent_skill=5):
    wagered = np.empty(n_games)
    payout = np.empty(n_games)
    winners = []
    checkpoint_hits = 0
    for g in range(n_games):
        w, p, winner, hit = simulate_one_game(params, rng, player_skill, opponent_skill)
        wagered[g] = w
        payout[g] = p
        winners.append(winner)
        checkpoint_hits += hit
    return wagered, payout, winners, checkpoint_hits


def bootstrap_rtp_ci(wagered, payout, rng, n_boot=2000, alpha=0.05):
    n = len(wagered)
    rtps = np.empty(n_boot)
    for b in range(n_boot):
        pick = rng.integers(0, n, n)
        rtps[b] = payout[pick].sum() / wagered[pick].sum()
    lo, hi = np.percentile(rtps, [100 * alpha / 2, 100 * (1 - alpha / 2)])
    return lo, hi


DEFAULT_PARAMS = dict(
    new_game_cost=20,
    flip_cost=2,
    move_cost=1,  # 對齊 HTML 現況；經濟參數 Phase 1-3 完成後用 sim 反解校準到目標 RTP 90-95%
    capture_reward={
        "soldier": 4, "cannon": 5, "horse": 9, "chariot": 12,
        "elephant": 16, "advisor": 20, "general": 29,
    },
    win_bonus=30,
    lose_penalty=30,
    draw_bonus=50,
    draw_limit=60,
    flip_timeout_plies=8,    # 代表「30 秒沒翻棋」，秒數→回合數是估的，待 Roy 確認
    move_timeout_plies=16,   # 代表「1 分鐘沒動作」，沿用同一換算比例，待 Roy 確認
    max_plies=1000,
)


if __name__ == "__main__":
    N = 20000
    PLAYER_SKILL = 3   # 代表「一般玩家」
    OPPONENT_SKILL = 5  # 固定用最難的電腦對手，不再跑難度分級表

    rng = np.random.default_rng(42)
    wagered, payout, winners, checkpoint_hits = run_monte_carlo(
        N, DEFAULT_PARAMS, rng, PLAYER_SKILL, OPPONENT_SKILL
    )

    rtp = payout.sum() / wagered.sum()
    ci_rng = np.random.default_rng(43)
    lo, hi = bootstrap_rtp_ci(wagered, payout, ci_rng)

    win_rate = winners.count("win") / N
    lose_rate = winners.count("lose") / N
    draw_rate = winners.count("draw") / N

    print(f"games={N}  player_skill={PLAYER_SKILL}（{SKILL_LABELS[PLAYER_SKILL]}）  opponent_skill={OPPONENT_SKILL}（{SKILL_LABELS[OPPONENT_SKILL]}）")
    print(f"win_rate={win_rate:.4f} lose_rate={lose_rate:.4f} draw_rate={draw_rate:.4f}")
    print(f"total_wagered={wagered.sum():.1f} total_payout={payout.sum():.1f}")
    print(f"RTP={rtp*100:.2f}%  95% CI=[{lo*100:.2f}%, {hi*100:.2f}%]")
    print(f"avg_net_per_game={(payout - wagered).mean():.3f}")
    print(f"player_checkpoint_hit_rate={checkpoint_hits / N:.4%}（模擬中不影響輸贏，僅供參考）")
