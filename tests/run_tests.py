"""迴歸測試框架。三層驗證：
1. Smoke test — 10 個固定 seed 局面用新 policy 跑 200 plies 不 crash
2. Content test — hand-crafted 局面（tests/content_cases.json）Python 版 action == 期望值
3. Python↔JS 等價 — 呼叫 build_html.py --verify 確認 HTML JS port 沒 bug

新版 policy 改動（權重、邏輯、port）之後必須全部 pass 才能 merge。
"""

from __future__ import annotations
import sys, os, json, subprocess
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import numpy as np
from engine import legal_actions, apply_action, opponent_of, new_board
from policy_baseline import choose_action as baseline_choose
from policy_v1 import choose_action as v1_choose
from policy_v2_bayes import choose_action as v2_choose

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)


def _smoke_test():
    """跑 10 個固定 seed × 3 policy × 200 plies，只驗不 crash"""
    seeds = [7, 42, 123, 999, 2024, 31337, 777, 8888, 65535, 1]
    print(f"[1/3] Smoke: {len(seeds)} seeds × 3 policies × 200 plies")
    fail = 0
    for policy_name, policy in [
        ("baseline", lambda b, c, r: baseline_choose(b, c, r)),
        ("v1", lambda b, c, r: v1_choose(b, c, r, depth=3)),
        ("v2", lambda b, c, r: v2_choose(b, c, r, depth=3)),
    ]:
        for seed in seeds:
            board = new_board(np.random.default_rng(seed))
            turn = "red"
            try:
                for _ in range(200):
                    acts = legal_actions(board, turn)
                    if not acts: break
                    a = policy(board, turn, np.random.default_rng(seed))
                    apply_action(board, a)
                    turn = opponent_of(turn)
            except Exception as e:
                print(f"  ✗ {policy_name} seed={seed}: {e}")
                fail += 1
    print(f"  {30 - fail}/30 pass")
    return fail == 0


# 期望動作（若新版 policy 改變決策 → mismatch，需人工 review）
# 註：只列決策明顯的 case；exact action 可能因權重微調而漂，判 mismatch 是 warning 不是 hard fail
EXPECTED = {
    "midgame_capture_opportunity": {
        # red_chariot rank=4，鄰接的 black_advisor rank=6，不能吃 → 應 move
        "baseline": {"type": "move"}, "v1": {"type": "move"}, "v2": {"type": "move"},
    },
    "general_at_risk": {
        # red_general 鄰接 black_soldier（唯一能吃將的敵子）→ 必閃
        "baseline": {"type": "move"}, "v1": {"type": "move"}, "v2": {"type": "move"},
    },
    "cannon_screen_capture": {
        # 紅炮直線隔一暗棋打到黑車 → 該吃
        "baseline": {"type": "capture", "dst": 8}, "v1": {"type": "capture", "dst": 8},
        "v2": {"type": "capture", "dst": 8},
    },
    "midgame_with_hidden_pool": {
        # 紅仕（rank 6）吃黑車（rank 4）是能吃且最大子 → 該吃
        "baseline": {"type": "capture"}, "v1": {"type": "capture"}, "v2": {"type": "capture"},
    },
}


def _content_test():
    print("\n[2/3] Content: hand-crafted 局面（tests/content_cases.json）")
    r = subprocess.run(["python", os.path.join(HERE, "gen_python_actions.py")],
                       env={**os.environ, "PYTHONUTF8": "1"},
                       capture_output=True, text=True, cwd=ROOT)
    if r.returncode != 0:
        print(f"  ✗ 產生器失敗：{r.stderr}"); return False
    py_actions = json.loads(open(os.path.join(HERE, "python_actions.json"), encoding="utf-8").read())
    fail = 0
    total = 0
    for case_name, expected in EXPECTED.items():
        actual = py_actions.get(case_name, {})
        for policy in ["baseline", "v1", "v2"]:
            total += 1
            exp = expected[policy]
            act = actual.get(policy) or {}
            ok = all(act.get(k) == v for k, v in exp.items())
            if ok:
                print(f"  ✓ {case_name}/{policy}: {act}")
            else:
                print(f"  ✗ {case_name}/{policy}: got {act}, expected match {exp}")
                fail += 1
    print(f"  {total - fail}/{total} pass")
    return fail == 0


def _equivalence_test():
    print("\n[3/3] Python↔JS 等價（build_html.py --verify）")
    r = subprocess.run(["python", os.path.join(ROOT, "build_html.py"), "--verify"],
                       env={**os.environ, "PYTHONUTF8": "1"},
                       capture_output=True, text=True, cwd=ROOT)
    ok = r.returncode == 0
    print(r.stdout.strip())
    return ok


def main():
    ok1 = _smoke_test()
    ok2 = _content_test()
    ok3 = _equivalence_test()
    print(f"\n總結：smoke={'✓' if ok1 else '✗'}  content={'✓' if ok2 else '✗'}  js_equiv={'✓' if ok3 else '✗'}")
    return 0 if (ok1 and ok2 and ok3) else 1


if __name__ == "__main__":
    sys.exit(main())
