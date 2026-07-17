"""v1 / baseline 對戰 skill=1/2/3 弱玩家，量化「NPC 對真人的碾壓程度」+ RTP。

暗棋雙強對戰結構性和局，v1 vs baseline 沒法判勝負。真正該量化的是：
把新 NPC 部署後，各等級玩家的 RTP / 勝率變成什麼樣。
"""

from __future__ import annotations
import sys, os, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import numpy as np
from engine import legal_actions, apply_action, new_board, opponent_of, RANK
from policy_baseline import choose_action as baseline_choose
from policy_v1 import choose_action as v1_choose

# 從 sim.py 抽出弱玩家 policy（repo 根目錄下的本地副本，見上方 sys.path.insert）
from darkchess_rtp_sim import choose_action as sim_choose  # skill 1-4 版

DEFAULT_PARAMS = dict(
    new_game_cost=20, flip_cost=2, move_cost=1,
    capture_reward={"soldier": 4, "cannon": 5, "horse": 9, "chariot": 12,
                    "elephant": 16, "advisor": 20, "general": 29},
    win_bonus=30, lose_penalty=30, draw_bonus=50, draw_limit=60,
)


def make_weak(skill):
    """把 sim.py 的 skill 1-4 包裝成 (board, color, rng) -> action"""
    return lambda b, c, r: sim_choose(b, c, r, skill=skill)


def simulate_game(player_policy, npc_policy, rng, params):
    """玩家紅方（第一手翻決定陣營，但這裡玩家永遠 red 簡化）；wagered/payout 只算玩家"""
    board = new_board(rng)
    wagered = params["new_game_cost"]
    payout = 0.0
    turn = "red"
    player_color = None
    no_progress = 0
    winner = "draw"

    for _ in range(1000):
        acts = legal_actions(board, turn)
        if not acts:
            winner = opponent_of(turn)
            break
        is_player = (player_color is None) or (turn == player_color)
        policy = player_policy if is_player else npc_policy
        action = policy(board, turn, rng)
        result = apply_action(board, action)
        if action[0] == "flip" and player_color is None:
            player_color = board[action[1]]["color"]
            turn = player_color

        progressed = result["type"] in ("flip", "capture")
        prospective = 0 if progressed else no_progress + 1
        triggers_draw = prospective >= params["draw_limit"]

        if is_player:
            if result["type"] == "flip":
                wagered += params["flip_cost"]
            elif result["type"] == "capture":
                payout += params["capture_reward"][result["captured_kind"]]
            elif not triggers_draw:
                wagered += params["move_cost"]
        no_progress = prospective
        if triggers_draw:
            winner = "draw"; break
        turn = opponent_of(turn)

    if winner == "draw":
        payout += params["draw_bonus"]; outcome = "draw"
    elif winner == player_color:
        payout += params["win_bonus"]; outcome = "win"
    else:
        wagered += params["lose_penalty"]; outcome = "lose"
    return wagered, payout, outcome


def run_matches(player_policy, npc_policy, n, seed, params):
    ws, ps, outs = [], [], []
    for g in range(n):
        rng = np.random.default_rng(seed + g)
        w, p, o = simulate_game(player_policy, npc_policy, rng, params)
        ws.append(w); ps.append(p); outs.append(o)
    ws = np.array(ws); ps = np.array(ps)
    rtp = ps.sum() / ws.sum()
    wr = outs.count("win") / n; lr = outs.count("lose") / n; dr = outs.count("draw") / n
    return rtp, wr, lr, dr


if __name__ == "__main__":
    N = int(sys.argv[1]) if len(sys.argv) > 1 else 100
    depth = int(sys.argv[2]) if len(sys.argv) > 2 else 3

    def v1_at_depth(b, c, r):
        return v1_choose(b, c, r, depth=depth)

    print(f"每格 N={N} 局，v1 depth={depth}\n")
    print(f"{'玩家':<20} {'NPC':<15} {'RTP':>7}  {'win':>5} {'lose':>5} {'draw':>5}  {'sec':>5}")
    print("-" * 70)
    for skill, label in [(1, "skill=1隨機"), (2, "skill=2能吃就吃"), (3, "skill=3吃最大")]:
        weak = make_weak(skill)
        for npc_name, npc in [("baseline", baseline_choose), (f"v1_d{depth}", v1_at_depth)]:
            t0 = time.time()
            rtp, wr, lr, dr = run_matches(weak, npc, N, seed=42, params=DEFAULT_PARAMS)
            dt = time.time() - t0
            print(f"{label:<20} {npc_name:<15} {rtp*100:>6.2f}% {wr:>5.2f} {lr:>5.2f} {dr:>5.2f}  {dt:>4.0f}s")
