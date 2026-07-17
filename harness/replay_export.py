"""HL loop 第 3 步：把 selfplay / weak-vs-npc 的失敗場景匯出成可讀 log。

「失敗」定義：對 NPC 而言，玩家（弱方）拿到高 RTP 的局面。
匯出 top-N 局，每局含 action sequence + 每步 material diff + 註解點，
供 coding agent（我）讀完診斷 v_next 的 evaluator 該怎麼調。
"""

from __future__ import annotations
import sys, os
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import numpy as np
from engine import (RANK, KINDS_ORDER, legal_actions, apply_action, new_board,
                    opponent_of)
from harness.test_vs_weak import make_weak, DEFAULT_PARAMS

KIND_ABBR = {"soldier": "兵", "cannon": "炮", "horse": "馬", "chariot": "車",
             "elephant": "象", "advisor": "士", "general": "將"}
COLOR_ABBR = {"red": "紅", "black": "黑"}


def _fmt_cell(cell):
    if cell is None:
        return "  ."
    if not cell["revealed"]:
        return " 暗"
    return f"{COLOR_ABBR[cell['color']]}{KIND_ABBR[cell['kind']]}"


def _fmt_board(board):
    lines = []
    for r in range(8):
        row = " ".join(_fmt_cell(board[r * 4 + c]) for c in range(4))
        lines.append(f"  {r}: {row}")
    return "\n".join(lines)


def _fmt_action(a):
    t, src, dst = a
    if t == "flip":
        return f"翻 {src}"
    if t == "move":
        return f"移 {src}->{dst}"
    return f"吃 {src}->{dst}"


def simulate_with_trace(player_policy, npc_policy, rng, params):
    """返回 (wagered, payout, outcome, trace) 其中 trace = [(ply, actor, action, note)]"""
    board = new_board(rng)
    wagered = params["new_game_cost"]
    payout = 0.0
    turn = "red"
    player_color = None
    no_progress = 0
    winner = "draw"
    trace = []

    for ply in range(1000):
        acts = legal_actions(board, turn)
        if not acts:
            winner = opponent_of(turn); break
        is_player = (player_color is None) or (turn == player_color)
        policy = player_policy if is_player else npc_policy
        action = policy(board, turn, rng)
        result = apply_action(board, action)
        if action[0] == "flip" and player_color is None:
            player_color = board[action[1]]["color"]
            turn = player_color
        note = ""
        if result["type"] == "capture":
            note = f"吃到 {COLOR_ABBR[result['captured_color']]}{KIND_ABBR[result['captured_kind']]}"
        trace.append((ply, "P" if is_player else "N", action, note))
        progressed = result["type"] in ("flip", "capture")
        prospective = 0 if progressed else no_progress + 1
        if is_player:
            if result["type"] == "flip":
                wagered += params["flip_cost"]
            elif result["type"] == "capture":
                payout += params["capture_reward"][result["captured_kind"]]
            elif prospective < params["draw_limit"]:
                wagered += params["move_cost"]
        no_progress = prospective
        if prospective >= params["draw_limit"]:
            winner = "draw"; break
        turn = opponent_of(turn)

    if winner == "draw":
        payout += params["draw_bonus"]; outcome = "draw"
    elif winner == player_color:
        payout += params["win_bonus"]; outcome = "win"
    else:
        wagered += params["lose_penalty"]; outcome = "lose"
    return wagered, payout, outcome, trace


def run_and_export(player_policy, npc_policy, n_games, top_n, out_path, seed=42, params=None):
    if params is None:
        params = DEFAULT_PARAMS
    games = []
    for g in range(n_games):
        rng = np.random.default_rng(seed + g)
        w, p, o, tr = simulate_with_trace(player_policy, npc_policy, rng, params)
        games.append({"game": g, "wagered": w, "payout": p, "outcome": o,
                      "rtp": p / w, "trace": tr})
    # 依 RTP 由高到低（對 NPC 而言最丟臉的局）
    games.sort(key=lambda x: -x["rtp"])
    top = games[:top_n]

    lines = [f"# NPC 失敗場景 top-{top_n} / {n_games} 局",
             f"平均 RTP={sum(g['rtp'] for g in games)/len(games)*100:.2f}%",
             f"贏局數={sum(1 for g in games if g['outcome']=='win')}",
             f"和局數={sum(1 for g in games if g['outcome']=='draw')}",
             ""]
    for rank, g in enumerate(top, 1):
        lines.append(f"## #{rank}  game={g['game']}  outcome={g['outcome']}  "
                     f"RTP={g['rtp']*100:.1f}%  wagered={g['wagered']:.0f}  payout={g['payout']:.0f}")
        lines.append("```")
        for ply, actor, action, note in g["trace"]:
            act_str = _fmt_action(action)
            actor_full = "玩家" if actor == "P" else "NPC "
            note_str = f"  # {note}" if note else ""
            lines.append(f"  ply {ply:>3}  {actor_full}  {act_str}{note_str}")
        lines.append("```")
        lines.append("")
    with open(out_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    print(f"→ {out_path} ({len(top)} 局)")


if __name__ == "__main__":
    from policy_v1 import choose_action as v1_choose
    from policy_v2_bayes import choose_action as v2_choose

    def v1(b, c, r): return v1_choose(b, c, r, depth=3)
    def v2(b, c, r): return v2_choose(b, c, r, depth=3)

    n = int(sys.argv[1]) if len(sys.argv) > 1 else 30
    weak = make_weak(3)
    run_and_export(weak, v2, n, top_n=5,
                   out_path=os.path.join(ROOT, "replay_v2_vs_skill3.md"))
