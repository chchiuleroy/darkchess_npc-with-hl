"""HTML 現況 NPC 邏輯的 Python 端映射（3-ply negamax + flip 啟發式）。

跟 darkchess_rtp_sim.py 的 skill=5 相同，抽出來讓 harness 可以 baseline vs v1 對戰。
"""

from __future__ import annotations
from engine import (RANK, DIRECTIONS, legal_actions, apply_copy,
                    neighbors, line_cells, opponent_of)

AI_SEARCH_DEPTH = 3


def _capture_gain(board, action):
    return RANK[board[action[2]]["kind"]] if action[0] == "capture" else 0


def _negamax(board, color, depth):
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
    noise = (rng.random() - 0.5) * 0.2
    return threat_penalty + support_bonus + noise


def _score_action(board, color, action, opp, rng):
    if action[0] == "flip":
        return _flip_heuristic(board, action[1], color, rng)
    gain = _capture_gain(board, action)
    follow_up = _negamax(apply_copy(board, action), opp, AI_SEARCH_DEPTH - 1)
    return gain - follow_up


def choose_action(board, color, rng):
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
