# NPC 版本迭代日誌

依 HL 論文精神：每次 evaluator 權重 / policy 邏輯改動都記錄 diff + 為什麼 + 對 baseline 的 RTP 影響。這份是 append-only 時間正序（舊→新）。

---

## 2026-07-17 v1.0 policy_v1（Phase 1 初版）

**新增能力**：
- Alpha-Beta pruning + move ordering（captures by rank desc）
- 期望值 flip（用當前池條件分佈 marginalize，取代 baseline 的 threat×0.6 啟發式）
- Evaluator = W_MATERIAL(1.0) × material_diff + W_HIDDEN_BIAS(0.5) × pool_bias

**vs skill=3 玩家（N=80）**：
- baseline（HTML 現況 3-ply negamax）：RTP 72.6%，win/lose/draw = 0/85/15
- v1（alpha-beta depth=4）：**RTP 53.9%**，win/lose/draw = 0/94/6

**進步**：對 skill=3 玩家的 RTP 壓迫 −18.7pp，勝率從 15% draw 降到 6%

**已知限制**：evaluator 只看 material + hidden_pool material，看不到「明子被鄰近暗棋潛在威脅」

---

## 2026-07-17 v2.0 policy_v2_bayes（Phase 2 初版）

**新增能力**：
- Belief-aware evaluator：多一項 `belief_threat` = 我方明子被「鄰近暗棋若翻出敵方大子」的期望威脅
- 精確 belief（不需 particle filter，因為暗棋池是可精確計數的 Categorical 分佈）

**初始權重**：W_BELIEF_THREAT_V2 = 0.30（憑感覺定）

**vs skill=3 玩家（N=40, d=3）**：
- v1 (d=3)：RTP 52.16%
- v2 (d=3, W=0.30)：**RTP 53.48%，draw=3%**——反而更弱

**診斷**：W=0.30 讓 NPC 過度避危險，選走位而非吃子，導致更多「60 步無進度和局」，`draw_bonus=50` 拉高玩家 RTP。

---

## 2026-07-17 v2.1 HL loop iter1 — weight sweep

**動作**：跑 W_BELIEF_THREAT_V2 ∈ {0.0, 0.05, 0.10, 0.15, 0.20, 0.30}，N=40 每點

**結果**（v2 depth=3 vs skill=3 玩家）：

| W_BELIEF_THREAT | RTP | win / lose / draw |
|---:|---:|---:|
| 0.00 | 52.16% | 0 / 97 / 3 |
| 0.05 | 51.87% | 0 / 100 / 0 |
| 0.10 | 50.11% | 0 / 100 / 0 |
| 0.15 | 49.12% | 0 / 100 / 0 |
| **0.20** | **48.47%** | 0 / 100 / 0 |
| 0.30 | 53.48% | 0 / 97 / 3 |

**結論**：sweet spot = **0.20**（−3.7pp 相對於 v2 with 0.30，−4pp 相對於 v1）

**權重更新**：`W_BELIEF_THREAT_V2 = 0.20`

**下一輪待驗**：
- W_HIDDEN_BIAS 也做 sweep（目前 0.5 未經測試）
- W_MATERIAL 通常鎖 1.0 當基準，不該動
- 加 `belief_opportunity`（我方大子的期望吃子機會）

---

## 2026-07-17 v2.2 HL loop iter2 — 加 belief_opportunity + general_at_risk

**動機**：讀 `replay_v2_vs_skill3.md` top-1 局面（game=8, RTP=89.6%）發現：
- ply 32 玩家吃到 NPC 的將（-29 分）——沒 general 保護
- ply 50+ NPC 大量 move 而非吃子——belief_threat 太保守，缺 opportunity 對稱項

**新增評估函數項**：
- `belief_opportunity`：對稱於 belief_threat——我方明子鄰接暗棋若翻出可被我吃的敵子，期望收益
- `general_at_risk`：將被明子/炮隔子/暗棋（P(opp soldier) > 15%）任一威脅 → 極大 penalty
- 權重：`W_BELIEF_OPPORTUNITY_V2 = 0.15`, `W_GENERAL_AT_RISK_V2 = 3.0`

**W_OPP sweep（v2 d=3, N=25）**：

| W_OPP | skill=3 RTP (draw%) | skill=4 RTP (draw%) |
|---:|---:|---:|
| 0.00 | 55.76% (0%) | 57.15% (20%) |
| 0.10 | 53.90% (0%) | 60.71% (16%) |
| **0.15** | **47.79% (0%)** | 62.62% (20%) |
| 0.25 | 57.67% (12%) | 51.97% (8%) |
| 0.40 | 54.41% (0%) | 62.50% (24%) |
| 0.60 | 48.94% (0%) | 73.57% (36%) |

**發現 multi-objective trade-off**：
- 對 skill=3 最壓迫：W_OPP=0.15 (47.8%)
- 對 skill=4 最壓迫：W_OPP=0.25 (52.0%)
- 沒有單一 W_OPP 對兩者都最好

**決策**：採用 **W_OPP=0.15**（優先服務一般玩家 skill=3）

**vs v2.1（iter1）比較**：
- v2.1 對 skill=3: 48.5%（N=40）
- v2.2 對 skill=3: 47.8%（N=25）
- **差異在雜訊範圍內**（±3-5pp @ N=25）——iter2 沒帶來明顯 gain，但保留 opp+gar 邏輯讓評估函數更完備、方向對

**HL loop 誠實回報**：iter2 邊際 gain 小。可能原因：general_at_risk 觸發率極低（將被吃是罕見事件）、opportunity 已隱含在 material_diff + hidden_bias。

**已 port 到 HTML JS**：`build_html.py --verify` 12/12 Python↔JS 等價確認

---

## 迭代方向的自我反省

從 iter1 → iter2 學到：
1. **W sweep 是最有效的診斷工具**——比手工調更快找到 sweet spot
2. **不同 skill 玩家有不同最佳權重**——單一 policy 難以兼顧全譜
3. **evaluator 的 marginal complexity 有邊際遞減**：加項比調權重難改善
4. **殘局是最大盲區**：v2 對 skill=4 有 20-40% 和局，靠 draw_bonus 撐 RTP 反而拉高玩家 RTP

**iter3 建議方向**（未執行）：
- 加 endgame table：明子數 ≤ 10 時切換到不同策略（積極追殺而非避戰）
- 反 draw：eval 加 `-W_DRAW_PENALTY × no_progress_streak` 讓 NPC 主動避免和局
- 或動態調整權重：`W_BELIEF_THREAT_V2 = f(revealed_ratio)` 開盤保守後段激進
