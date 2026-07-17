"""從 Python policy_v1/v2 檔案抽出評估函數權重常數，同步到 HTML 內對應的 JS 常數。
同時提供行為等價驗證：Python vs HTML JS 在同一組 hand-crafted 局面該回同一個 action。

不做完整 Python→JS transpiler（工程量爆炸）；只同步 HL loop 最常動的權重 + 用 fuzz test 驗行為。
用法：
  python build_html.py             # dry-run 常數 diff
  python build_html.py --apply     # 實際寫入常數到 HTML
  python build_html.py --verify    # 跑 tests/content_cases.json，比對 Python↔JS action
"""

from __future__ import annotations
import re, sys, os, json, subprocess
from pathlib import Path

ROOT = Path(__file__).parent
HTML = ROOT / "darkchess_rtp_game.html"

# 定義：Python 常數 → HTML JS 常數
SYNC_MAP = [
    # (py_file, py_name, js_name)
    ("policy_v1.py", "MAX_DEPTH", "V1_DEPTH"),
    ("policy_v1.py", "W_MATERIAL", "W_MATERIAL_V1"),
    ("policy_v1.py", "W_HIDDEN_BIAS", "W_HIDDEN_BIAS_V1"),
    ("policy_v2_bayes.py", "MAX_DEPTH_V2", "V2_DEPTH"),
    ("policy_v2_bayes.py", "W_MATERIAL_V2", "W_MATERIAL_V2"),
    ("policy_v2_bayes.py", "W_HIDDEN_BIAS_V2", "W_HIDDEN_BIAS_V2"),
    ("policy_v2_bayes.py", "W_BELIEF_THREAT_V2", "W_BELIEF_THREAT_V2"),
    ("policy_v2_bayes.py", "W_BELIEF_OPPORTUNITY_V2", "W_BELIEF_OPPORTUNITY_V2"),
    ("policy_v2_bayes.py", "W_GENERAL_AT_RISK_V2", "W_GENERAL_AT_RISK_V2"),
]


def extract_py_value(py_content, name):
    # 支援 `NAME = 0.5` 或 `NAME = 1.0  # comment`
    m = re.search(rf"^{re.escape(name)}\s*=\s*([\d.]+)", py_content, re.MULTILINE)
    return m.group(1) if m else None


def replace_js_const(html, js_name, new_value):
    # 支援 `const V1_DEPTH = 4;` 或 `const W_XXX = 0.5; // comment`
    pattern = rf"(const\s+{re.escape(js_name)}\s*=\s*)([\d.]+)(\s*;.*)"
    return re.subn(pattern, rf"\g<1>{new_value}\g<3>", html, count=1, flags=re.MULTILINE)


def verify_behavior_equivalence():
    """跑 tests/gen_python_actions.py + tests/gen_js_actions.js，diff 兩份 JSON"""
    tests_dir = ROOT / "tests"
    py_out = tests_dir / "python_actions.json"
    js_out = tests_dir / "js_actions.json"

    print("→ 跑 Python 端 action 產生器")
    r = subprocess.run(["python", str(tests_dir / "gen_python_actions.py")],
                       env={**os.environ, "PYTHONUTF8": "1"},
                       capture_output=True, text=True, cwd=str(ROOT))
    if r.returncode != 0:
        print("Python 端失敗：", r.stderr)
        return 1
    print("→ 跑 Node 端 action 產生器（HTML JS）")
    r = subprocess.run(["node", str(tests_dir / "gen_js_actions.js")],
                       capture_output=True, text=True, cwd=str(ROOT))
    if r.returncode != 0:
        print("Node 端失敗：", r.stderr)
        return 1

    py = json.loads(py_out.read_text(encoding="utf-8"))
    js = json.loads(js_out.read_text(encoding="utf-8"))

    print("\n行為等價 diff（Python vs JS）:")
    diffs = 0
    for name, py_actions in py.items():
        js_actions = js.get(name, {})
        if js_actions.get("_skipped"):
            print(f"  {name}: SKIP ({js_actions['_skipped']})")
            continue
        for policy in ["baseline", "v1", "v2"]:
            pa = py_actions.get(policy)
            ja = js_actions.get(policy)
            if pa == ja:
                print(f"  ✓ {name} / {policy}: {pa}")
            else:
                print(f"  ✗ {name} / {policy}: Python={pa}  JS={ja}")
                diffs += 1
    if diffs == 0:
        print("\n全部 Python↔JS 等價")
        return 0
    else:
        print(f"\n{diffs} 個不等價——port 有 bug")
        return 1


def main():
    if "--verify" in sys.argv:
        sys.exit(verify_behavior_equivalence())

    apply = "--apply" in sys.argv
    html = HTML.read_text(encoding="utf-8")
    changes = []
    diffs = []

    for py_file, py_name, js_name in SYNC_MAP:
        py_path = ROOT / py_file
        py_content = py_path.read_text(encoding="utf-8")
        val = extract_py_value(py_content, py_name)
        if val is None:
            print(f"  ⚠ {py_file}: 找不到 {py_name}")
            continue
        # 抓 HTML 中現值
        m = re.search(rf"const\s+{re.escape(js_name)}\s*=\s*([\d.]+)", html)
        current = m.group(1) if m else None
        if current is None:
            print(f"  ⚠ HTML 內找不到 const {js_name}")
            continue
        if current == val:
            print(f"  = {py_name} → {js_name}: {val} (已同步)")
        else:
            diffs.append((py_name, js_name, current, val))
            print(f"  ≠ {py_name} → {js_name}: HTML={current} → Python={val} {'（將更新）' if apply else '（dry-run）'}")

    if apply and diffs:
        for py_name, js_name, cur, val in diffs:
            html, n = replace_js_const(html, js_name, val)
            if n == 0:
                print(f"  ✗ 替換 {js_name} 失敗")
        HTML.write_text(html, encoding="utf-8")
        print(f"→ 寫入 {HTML}")
    elif not apply and diffs:
        print(f"\n{len(diffs)} 個差異；加 --apply 實際寫入")
    else:
        print("\n全部同步")


if __name__ == "__main__":
    main()
