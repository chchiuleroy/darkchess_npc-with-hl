"""RTP 校準：給定 NPC 難度 + 目標玩家 skill + 目標 RTP，反解 capture_reward 縮放。

方法：對 capture_reward 全體 × k 做網格掃描，找出讓 RTP 落進目標區間的 k。
不動 flip_cost / move_cost / bonuses（避免動太多變數），只縮放 capture reward。

用法：
  python calibrate_rtp.py --npc master --player 3 --target 0.90 0.95
"""

from __future__ import annotations
import sys, os, argparse, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import numpy as np
from harness.test_vs_weak import run_matches, make_weak, DEFAULT_PARAMS
from policy_baseline import choose_action as baseline_choose
from policy_v1 import choose_action as v1_choose


def get_npc(name):
    if name == "master":
        return baseline_choose
    if name == "challenger":
        return lambda b, c, r: v1_choose(b, c, r, depth=4)
    raise ValueError(f"unknown npc: {name}")


def scale_rewards(base, k):
    p = dict(base)
    p["capture_reward"] = {kd: int(round(v * k)) for kd, v in base["capture_reward"].items()}
    return p


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--npc", default="master", choices=["master", "challenger"])
    ap.add_argument("--player", type=int, default=3)
    ap.add_argument("--target", nargs=2, type=float, default=[0.90, 0.95])
    ap.add_argument("--n", type=int, default=200)
    ap.add_argument("--k-min", type=float, default=1.0)
    ap.add_argument("--k-max", type=float, default=3.0)
    ap.add_argument("--k-step", type=float, default=0.1)
    args = ap.parse_args()

    npc = get_npc(args.npc)
    player = make_weak(args.player)

    print(f"NPC={args.npc}  Player skill={args.player}  Target RTP={args.target[0]:.2f}-{args.target[1]:.2f}  N={args.n}/point")
    print(f"{'k':>6} {'RTP':>7} {'win':>6} {'lose':>6} {'draw':>6} {'sec':>5}  範圍內")
    print("-" * 60)

    hits = []
    k = args.k_min
    while k <= args.k_max + 1e-9:
        params = scale_rewards(DEFAULT_PARAMS, k)
        t0 = time.time()
        rtp, wr, lr, dr = run_matches(player, npc, args.n, seed=1000, params=params)
        dt = time.time() - t0
        in_range = args.target[0] <= rtp <= args.target[1]
        print(f"{k:>6.2f} {rtp*100:>6.2f}% {wr:>5.2f} {lr:>5.2f} {dr:>5.2f}  {dt:>4.0f}s  {'✓' if in_range else ''}")
        if in_range:
            hits.append((k, rtp))
        k += args.k_step

    print()
    if hits:
        best_k, best_rtp = min(hits, key=lambda x: abs(x[1] - sum(args.target) / 2))
        print(f"建議 k={best_k:.2f}（RTP={best_rtp*100:.2f}%），對應 capture_reward:")
        params = scale_rewards(DEFAULT_PARAMS, best_k)
        for kd, v in params["capture_reward"].items():
            print(f"  {kd:>10}: {DEFAULT_PARAMS['capture_reward'][kd]:>3} → {v}")
    else:
        print(f"⚠ 範圍 [{args.k_min}, {args.k_max}] 內找不到落在目標區間的 k，考慮擴大範圍或改調 win_bonus/draw_bonus")


if __name__ == "__main__":
    main()
