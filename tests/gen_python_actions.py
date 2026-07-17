"""讀 content_cases.json，用 Python policy 產生 action，存 python_actions.json。

用途：build_html.py --verify 拿去跟 Node 版跑的 js_actions.json 比對，驗證行為等價。
"""

from __future__ import annotations
import sys, os, json
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import numpy as np
from engine import new_board
from policy_baseline import choose_action as baseline_choose
from policy_v1 import choose_action as v1_choose
from policy_v2_bayes import choose_action as v2_choose

HERE = os.path.dirname(os.path.abspath(__file__))
CASES = os.path.join(HERE, "content_cases.json")
OUT = os.path.join(HERE, "python_actions.json")


def build_board(case):
    if "board" in case:
        return [dict(c) if c else None for c in case["board"]]
    if case.get("board_setup") == "all_hidden_shuffled_seed42":
        rng = np.random.default_rng(42)
        return new_board(rng)
    raise ValueError(f"unknown board_setup for {case['name']}")


def action_key(a):
    """把 tuple ('capture', 5, 6) 統一成 dict 好跟 JS 比對"""
    if a is None:
        return None
    t, s, d = a
    return {"type": t, "src": s, "dst": d}


def main():
    with open(CASES, encoding="utf-8") as f:
        data = json.load(f)
    rng = np.random.default_rng(0)  # policies that use rng (baseline flip heuristic) — 但 v1/v2 不用

    results = {}
    for case in data["cases"]:
        name = case["name"]
        board = build_board(case)
        color = case["color_to_move"]
        results[name] = {
            "baseline": action_key(baseline_choose(board, color, np.random.default_rng(0))),
            "v1": action_key(v1_choose(board, color, np.random.default_rng(0), depth=3)),
            "v2": action_key(v2_choose(board, color, np.random.default_rng(0), depth=3)),
        }
        print(f"  {name}: baseline={results[name]['baseline']}  v1={results[name]['v1']}  v2={results[name]['v2']}")

    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=2)
    print(f"→ {OUT}")


if __name__ == "__main__":
    main()
