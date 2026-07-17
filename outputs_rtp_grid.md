# NPC × 玩家 RTP grid
N=30 / cell, params=DEFAULT (move_cost=1)  ｜ 產生於 2026-07-17

## 關鍵發現

1. **rookie/casual/adept 三級 NPC 目前經濟開賭場破產**：skill=2-4 玩家 RTP 都遠超 100%（145-378%），這三級只能當純娛樂/教學模式
2. **master（現況 HTML NPC）對 skill=4 = 90.0%**，剛好落進你原本 90-95% 目標下限
3. **challenger（v1）> master 顯著**：skill=3 玩家從 72.6%（master）→ 46.7%（challenger），−26pp 壓迫
4. **elite（v2 belief-aware）反有兩極**：對 skill=1/2 弱玩家更狠（19% / 49%），對 skill=3/4 中強玩家反略遜於 challenger（53% vs 47%; 63% vs 60%）——`belief_threat` 讓 NPC 對「能算後手的對手」過度保守；HL loop iter2 應該做 `W_BELIEF_THREAT_V2` × player-skill 的交叉 sweep
5. **玩家勝率**：對 master 以上 NPC，所有 skill 等級的玩家勝率都是 **0%**，靠 draw_bonus 撐 RTP

## RTP 校準建議

若目標「分級 RTP」（不同難度不同 RTP，玩家自選）：

| 難度 | 目前 skill=3 玩家 RTP | 建議目標 | 需要動作 |
|---|---|---|---|
| rookie | 371% | 100-110% | 減 capture_reward × 0.3 或加 lose_penalty |
| casual | 212% | 100-110% | 減 capture_reward × 0.5 |
| adept  | 158% | 95-105%  | 減 capture_reward × 0.65 |
| master | 73%  | 88-95%   | 加 capture_reward × 1.25 |
| challenger | 47% | 82-90% | 加 capture_reward × 1.75 |
| elite  | 53%  | 82-90%   | 加 capture_reward × 1.65 |

實測用 `python calibrate_rtp.py --npc <name> --player 3 --target 0.85 0.90`。



| 玩家 skill \ NPC | rookie | casual | adept | master | challenger | elite |
|---|---|---|---|---|---|---|
| skill=1 | 110.2% | 36.2% | 33.3% | 29.8% | 20.8% | 18.8% |
| skill=2 | 377.6% | 217.7% | 145.6% | 68.2% | 50.3% | 48.9% |
| skill=3 | 370.7% | 212.2% | 158.2% | 72.6% | 46.7% | 53.0% |
| skill=4 | 368.2% | 255.0% | 188.5% | 90.0% | 59.9% | 63.4% |

## 玩家勝率
| 玩家 skill \ NPC | rookie | casual | adept | master | challenger | elite |
|---|---|---|---|---|---|---|
| skill=1 | 7% | 0% | 0% | 0% | 0% | 0% |
| skill=2 | 97% | 57% | 17% | 0% | 0% | 0% |
| skill=3 | 100% | 63% | 27% | 0% | 0% | 0% |
| skill=4 | 100% | 70% | 23% | 0% | 0% | 0% |

## 和局率
| 玩家 skill \ NPC | rookie | casual | adept | master | challenger | elite |
|---|---|---|---|---|---|---|
| skill=1 | 83% | 0% | 0% | 0% | 0% | 0% |
| skill=2 | 3% | 13% | 27% | 13% | 3% | 0% |
| skill=3 | 0% | 7% | 30% | 13% | 0% | 3% |
| skill=4 | 0% | 27% | 70% | 40% | 23% | 23% |