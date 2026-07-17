"""跑 4 玩家 skill × 5 難度 NPC 的完整 RTP 表格。

輸出到 outputs 目錄，供 README + RTP 校準決策參考。
"""

from __future__ import annotations
import sys, os, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from harness.test_vs_weak import run_matches, make_weak, DEFAULT_PARAMS
from policy_baseline import choose_action as baseline_choose
from policy_v1 import choose_action as v1_choose
from policy_v2_bayes import choose_action as v2_choose

# 弱 NPC 直接用 sim.py 的 skill=1/2/4 當「新手/一般/熟手」（repo 根目錄下的本地副本）
from darkchess_rtp_sim import choose_action as sim_choose


def npc_rookie(b, c, r):  return sim_choose(b, c, r, skill=1)
def npc_casual(b, c, r):  return sim_choose(b, c, r, skill=2)
def npc_adept(b, c, r):   return sim_choose(b, c, r, skill=4)
def npc_master(b, c, r):  return baseline_choose(b, c, r)
def npc_challenger(b, c, r): return v1_choose(b, c, r, depth=3)  # d=3 加速 grid
def npc_elite(b, c, r):   return v2_choose(b, c, r, depth=3)

NPCS = [
    ("rookie", npc_rookie),
    ("casual", npc_casual),
    ("adept", npc_adept),
    ("master", npc_master),
    ("challenger", npc_challenger),
    ("elite", npc_elite),
]

PLAYERS = [1, 2, 3, 4]


def main():
    N = int(sys.argv[1]) if len(sys.argv) > 1 else 30
    out_path = r"C:\Users\roy\darkchess_npc\outputs_rtp_grid.md"
    print(f"完整 RTP grid: {len(PLAYERS)} 玩家 × {len(NPCS)} NPC × N={N}")

    grid = {}  # (skill, npc_name) -> {rtp, win, lose, draw, sec}
    t_all = time.time()
    for skill in PLAYERS:
        player = make_weak(skill)
        for npc_name, npc in NPCS:
            t0 = time.time()
            rtp, wr, lr, dr = run_matches(player, npc, N, seed=1000 + skill,
                                          params=DEFAULT_PARAMS)
            dt = time.time() - t0
            grid[(skill, npc_name)] = dict(rtp=rtp, win=wr, lose=lr, draw=dr, sec=dt)
            print(f"  skill={skill} vs {npc_name:<12}  RTP={rtp*100:>6.2f}%  "
                  f"w/l/d={wr:.2f}/{lr:.2f}/{dr:.2f}  {dt:>4.0f}s")
    print(f"總計 {time.time()-t_all:.0f}s")

    # 輸出 markdown
    lines = ["# NPC × 玩家 RTP grid", f"N={N} / cell, params=DEFAULT (move_cost=1)", ""]
    lines.append("| 玩家 skill \\ NPC | " + " | ".join(n for n, _ in NPCS) + " |")
    lines.append("|" + "---|" * (len(NPCS) + 1))
    for skill in PLAYERS:
        row = [f"skill={skill}"]
        for npc_name, _ in NPCS:
            g = grid[(skill, npc_name)]
            row.append(f"{g['rtp']*100:.1f}%")
        lines.append("| " + " | ".join(row) + " |")

    lines.append("\n## 玩家勝率")
    lines.append("| 玩家 skill \\ NPC | " + " | ".join(n for n, _ in NPCS) + " |")
    lines.append("|" + "---|" * (len(NPCS) + 1))
    for skill in PLAYERS:
        row = [f"skill={skill}"]
        for npc_name, _ in NPCS:
            g = grid[(skill, npc_name)]
            row.append(f"{g['win']*100:.0f}%")
        lines.append("| " + " | ".join(row) + " |")

    lines.append("\n## 和局率")
    lines.append("| 玩家 skill \\ NPC | " + " | ".join(n for n, _ in NPCS) + " |")
    lines.append("|" + "---|" * (len(NPCS) + 1))
    for skill in PLAYERS:
        row = [f"skill={skill}"]
        for npc_name, _ in NPCS:
            g = grid[(skill, npc_name)]
            row.append(f"{g['draw']*100:.0f}%")
        lines.append("| " + " | ".join(row) + " |")

    with open(out_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    print(f"→ {out_path}")


if __name__ == "__main__":
    main()
