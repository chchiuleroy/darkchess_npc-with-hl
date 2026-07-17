"""暗棋規則引擎（Python truth source）。

跟 darkchess_rtp_sim.py 的 legal_actions/apply_action 完全等價，只是搬到獨立模組
讓 policy_v1/v2 / harness 都用它。將來 sim.py 也應該改成 from engine import *。
"""

from __future__ import annotations

ROWS, COLS = 8, 4
KINDS_ORDER = ["soldier", "cannon", "horse", "chariot", "elephant", "advisor", "general"]
RANK = {k: i + 1 for i, k in enumerate(KINDS_ORDER)}
COUNTS = {"general": 1, "advisor": 2, "elephant": 2, "chariot": 2,
          "horse": 2, "cannon": 2, "soldier": 5}
DIRECTIONS = [(-1, 0), (1, 0), (0, -1), (0, 1)]

# 全 32 顆棋子的初始池（僅顏色×種類，用於暗棋池 marginalize）
FULL_POOL = []
for _color in ("red", "black"):
    for _kind, _cnt in COUNTS.items():
        FULL_POOL.extend([(_color, _kind)] * _cnt)


def idx(r, c):
    return r * COLS + c


def rc(i):
    return divmod(i, COLS)


def neighbors(i):
    r, c = divmod(i, COLS)
    out = []
    if r > 0: out.append(idx(r - 1, c))
    if r < ROWS - 1: out.append(idx(r + 1, c))
    if c > 0: out.append(idx(r, c - 1))
    if c < COLS - 1: out.append(idx(r, c + 1))
    return out


def line_cells(i, dr, dc):
    r, c = divmod(i, COLS)
    r += dr; c += dc
    out = []
    while 0 <= r < ROWS and 0 <= c < COLS:
        out.append(idx(r, c))
        r += dr; c += dc
    return out


def can_capture(attacker_kind, defender_kind):
    if attacker_kind == "soldier" and defender_kind == "general":
        return True
    if attacker_kind == "general" and defender_kind == "soldier":
        return False
    return RANK[attacker_kind] >= RANK[defender_kind]


def opponent_of(color):
    return "black" if color == "red" else "red"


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
    return {"type": "capture", "captured_kind": captured["kind"],
            "captured_color": captured["color"]}


def apply_copy(board, action):
    """安全的 shallow copy：flip 對 dict 內容有 mutate 風險，用 slot-level replace 迴避"""
    board2 = board.copy()
    kind, src, dst = action
    if kind == "flip":
        board2[src] = {**board2[src], "revealed": True}
    elif kind == "move":
        board2[dst] = board2[src]
        board2[src] = None
    else:
        board2[dst] = board2[src]
        board2[src] = None
    return board2


def hidden_pool(board):
    """回傳「還沒翻的棋子」的 (color, kind) 多重集合"""
    seen = []
    for cell in board:
        if cell is not None and cell["revealed"]:
            seen.append((cell["color"], cell["kind"]))
    remaining = list(FULL_POOL)
    for s in seen:
        remaining.remove(s)
    return remaining


def new_board(rng):
    pieces = []
    for color in ("red", "black"):
        for kind, cnt in COUNTS.items():
            for _ in range(cnt):
                pieces.append({"color": color, "kind": kind, "revealed": False})
    order = rng.permutation(len(pieces))
    return [pieces[k] for k in order]
