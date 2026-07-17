"""兩個 policy 對戰，統計勝率 + 平均長度。用於 v1 vs baseline / v2 vs v1 對照。

規則跟 darkchess_rtp_sim.simulate_one_game 一致，但把 policy 抽離讓對戰工具能傳入任意 choose_action(board, color, rng)。
"""

from __future__ import annotations
import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import numpy as np
from engine import legal_actions, apply_action, new_board, opponent_of


def play_one(policy_red, policy_black, rng, max_plies=1000, draw_limit=60):
    """紅方 = policy_red，黑方 = policy_black。回傳 (winner, plies, captures_red, captures_black)"""
    board = new_board(rng)
    turn = "red"
    no_progress = 0
    winner = "draw"
    plies_used = max_plies
    captures = {"red": 0, "black": 0}

    for ply in range(max_plies):
        acts = legal_actions(board, turn)
        if not acts:
            winner = opponent_of(turn)
            plies_used = ply
            break
        policy = policy_red if turn == "red" else policy_black
        action = policy(board, turn, rng)
        result = apply_action(board, action)
        if result["type"] == "capture":
            captures[turn] += 1
        progressed = result["type"] in ("flip", "capture")
        no_progress = 0 if progressed else no_progress + 1
        if no_progress >= draw_limit:
            winner = "draw"
            plies_used = ply + 1
            break
        turn = opponent_of(turn)

    return winner, plies_used, captures["red"], captures["black"]


def run_match(policy_a, policy_b, n_games, seed=42, max_plies=1000, draw_limit=60):
    """A vs B 各拿一半紅方；回傳 (a_wins, b_wins, draws, avg_plies)"""
    a_wins = b_wins = draws = 0
    total_plies = 0
    for g in range(n_games):
        rng = np.random.default_rng(seed + g)
        if g % 2 == 0:
            red, black = policy_a, policy_b
            winner, plies, _, _ = play_one(red, black, rng, max_plies, draw_limit)
            if winner == "red": a_wins += 1
            elif winner == "black": b_wins += 1
            else: draws += 1
        else:
            red, black = policy_b, policy_a
            winner, plies, _, _ = play_one(red, black, rng, max_plies, draw_limit)
            if winner == "red": b_wins += 1
            elif winner == "black": a_wins += 1
            else: draws += 1
        total_plies += plies
    return a_wins, b_wins, draws, total_plies / n_games


if __name__ == "__main__":
    import time
    from policy_baseline import choose_action as baseline_choose
    from policy_v1 import choose_action as v1_choose

    N = int(sys.argv[1]) if len(sys.argv) > 1 else 40
    depth = int(sys.argv[2]) if len(sys.argv) > 2 else 4

    def v1_at_depth(board, color, rng):
        return v1_choose(board, color, rng, depth=depth)

    draw_limit = int(sys.argv[3]) if len(sys.argv) > 3 else 60
    print(f"對戰 v1(depth={depth}) vs baseline，N={N} 局，各半紅方，draw_limit={draw_limit}")
    t0 = time.time()
    a, b, d, avg = run_match(v1_at_depth, baseline_choose, N, draw_limit=draw_limit)
    dt = time.time() - t0
    print(f"  v1 wins: {a}  baseline wins: {b}  draws: {d}  avg_plies: {avg:.1f}")
    print(f"  v1 win rate: {a/N*100:.1f}%  {dt:.1f}s ({dt/N*1000:.0f}ms/game)")
