# darkchess_npc

**English version**: [README.md](README.md)

暗棋（Chinese Dark Chess / Banqi）瀏覽器小遊戲的 **NPC 對手研發實驗室**。用 Python 當決策邏輯的「truth source」快速迭代 AI 對手的棋力與難度分級、量化對玩家的 RTP（Return To Player）表現，驗證穩定後再同步進正式上線的 HTML/JS 版本。

> **這是什麼 / 不是什麼**：這個資料夾的核心價值**不是**遊戲本身的 UI/前端，而是它的離線研發後端——規則引擎、六種難度的 AI policy、對戰/校準/測試工具，以及一套把 Python 端的決策邏輯與權重同步進 HTML 的 pipeline。可玩的遊戲（`darkchess_rtp_game.html`，單檔 HTML + 內嵌 JS）與最初的弱玩家模擬雛形（`darkchess_rtp_sim.py`）原本放在 repo 外的 `C:\Users\roy\`，為了讓這個 repo clone 下來就能直接執行，兩者都已複製一份進本資料夾根目錄。
>
> ⚠️ **工作流程提醒**：`build_html.py --apply` 現在讀寫的是 repo 內這份 `darkchess_rtp_game.html` 副本，**不會**自動同步回 `C:\Users\roy\darkchess_rtp_game.html` 原始檔。如果你平常是直接開那個原始檔玩遊戲，之後請改開 repo 內的版本，或自行手動把改好的副本複製回去——兩邊不會自動保持一致。

**TL;DR**
- 6 級難度 NPC（rookie → elite），棋力從純隨機到 Bayesian belief-aware alpha-beta 搜尋
- 遊戲經濟採 RTP（賠付/投入）機制，NPC 難度與經濟參數要聯合校準
- 開發方法論是「HL Loop」：selfplay → 匯出失敗場景 → 提假說 → 權重 sweep → 迴歸測試 → 同步上線 → 記錄
- 三層迴歸測試（smoke / 手工局面 / Python↔JS 行為等價）保護每次權重或邏輯改動

---

## 暗棋規則速覽

8×4 棋盤（32 格），雙方各 16 子、7 種棋子，開局全部反扣（「暗棋」）。棋子代號依戰力排序：

| Rank | kind | 常見中文名 | 數量/方 |
|---:|---|---|---:|
| 7 | general | 將／帥 | 1 |
| 6 | advisor | 士／仕 | 2 |
| 5 | elephant | 象／相 | 2 |
| 4 | chariot | 車／俥 | 2 |
| 3 | horse | 馬／傌 | 2 |
| 2 | cannon | 炮／砲 | 2 |
| 1 | soldier | 卒／兵 | 5 |

吃子規則（`engine.py::can_capture`）：

```math
\text{can\_capture}(a, d) =
\begin{cases}
\text{True} & a = \text{soldier},\ d = \text{general} \quad\text{(卒可吃將，唯一例外)} \\
\text{False} & a = \text{general},\ d = \text{soldier} \quad\text{(將不可吃卒)} \\
\text{rank}(a) \ge \text{rank}(d) & \text{otherwise}
\end{cases}
```

其他規則細節：
- **翻棋（flip）**：任何暗棋格都能翻開當作一手棋；玩家陣營由**第一次翻棋翻到的顏色**動態決定，不是預先指定
- **移動**：所有棋子（含炮）非吃子移動都只能走到相鄰空格一步，不能滑行
- **炮的吃子**：直線隔恰好一子（不論明暗、敵我）當「炮架」，炮架後緊接的下一顆子若是**明子且敵方**才能吃；隔子後方第一顆子不符合條件就不能吃（標準中國象棋炮規則）
- **和局**：連續 `draw_limit`（預設 60）手沒有翻棋或吃子發生 → 判和

## 系統架構：Python truth source ↔ 瀏覽器 JS

```
engine.py（規則引擎 / truth source）
   │
   ├─ policy_baseline.py   (難度：master)
   ├─ policy_v1.py         (難度：challenger)
   └─ policy_v2_bayes.py   (難度：elite)
          │
          ▼
   harness/*  ── selfplay.py / full_rtp_grid.py / test_vs_weak.py / replay_export.py
          │
          ▼
   VERSION_LOG.md  ── HL loop 迭代紀錄（讀 replay → 提假說 → weight sweep → 迴歸測試）
          │  權重調整回饋
          ▼
   policy_v1.py / policy_v2_bayes.py 常數更新
          │
          ▼
   build_html.py --apply  ──同步常數──▶  darkchess_rtp_game.html（repo 內的工作副本）
          │                                          │
          ▼                                          │
   build_html.py --verify  ◀──行為等價驗證── tests/gen_js_actions.js
```

`build_html.py` **不是**完整的 Python→JS transpiler（工程量太大，也沒必要），只做兩件事：
1. 把 `SYNC_MAP` 列出的權重常數從 Python 檔案正則抽出，寫回 HTML 內對應的 JS `const`
2. 用 `tests/content_cases.json` 的手工局面分別跑 Python 與（從 HTML 抽出 `<script>` 塞進 Node 執行的）JS policy，逐一 diff action，確保兩邊行為等價

## 資料夾結構

```
engine.py                     規則引擎（board 表示、legal_actions、apply_action、暗棋池 marginalize）
policy_baseline.py            master：3-ply negamax + flip 啟發式（現況 HTML NPC 的 Python 映射）
policy_v1.py                  challenger：Alpha-Beta + SEE 保底 + 期望值 flip + material/hidden_pool eval
policy_v2_bayes.py            elite：v1 基礎上加 belief_threat / belief_opportunity / general_at_risk
build_html.py                 同步 Python 權重常數 → HTML JS 常數；--verify 驗證行為等價
calibrate_rtp.py              給定難度 × 玩家 skill × 目標 RTP，網格搜尋 capture_reward 縮放倍率
darkchess_rtp_sim.py          最初的 RTP Monte Carlo 模擬雛形；rookie/casual/adept 三級弱玩家 policy（skill 1/2/4）與
                               master 對照組（skill=5）的來源，docstring 內有最初的規則/RTP/timeout 假設文件
darkchess_rtp_game.html       正式遊戲的工作副本（單檔 HTML + 內嵌 JS）；build_html.py 讀寫這一份，不是原始上線檔
VERSION_LOG.md                每次 evaluator 迭代的 diff + why + RTP 影響（append-only 時間正序）
outputs_rtp_grid.md           4 玩家 skill × 6 難度 NPC 的完整 RTP grid + 校準建議
replay_v2_vs_skill3.md        HL loop 產物：elite vs skill=3 玩家的失敗場景 top-5 逐手記錄
full_grid.log / baseline_*.txt  RTP 實測 log（含大樣本、帶 95% CI 的 master 驗證跑，CI 檔案內 ckpt 欄位是
                               「玩家連續發呆觸發是否繼續提示」的比例，不影響輸贏，見 darkchess_rtp_sim.py）

harness/
  selfplay.py                  兩個 policy 對戰，統計勝率/和局/平均局長
  test_vs_weak.py               policy vs 弱玩家（skill 1-4）的 RTP/勝率量化，含遊戲經濟 DEFAULT_PARAMS
  full_rtp_grid.py              批次跑滿 4×6 RTP grid，輸出 outputs_rtp_grid.md
  replay_export.py              HL loop 第 3 步：把 RTP 最差的 top-N 局匯出成可讀 markdown

tests/
  run_tests.py                  三層迴歸測試入口（smoke / content / Python↔JS 等價）
  content_cases.json            5 個手工設計局面（開局全暗、吃子時機、將的安全、炮隔子、belief 項）
  gen_python_actions.py         用 Python policy 對 content_cases.json 產生 action → python_actions.json
  gen_js_actions.js             把 darkchess_rtp_game.html 內嵌 JS 抽出塞進 Node，產生 → js_actions.json

.recall/                        Claude Code「recall」skill 的 session 工作記憶（非產品文件，見下方備註）
```

## 六級難度 NPC 對照

| 選項 | 內部代號 | 決策邏輯 | 來源檔 |
|---|---|---|---|
| 新手 | rookie | 純隨機 | `darkchess_rtp_sim.py` skill=1 |
| 一般 | casual | 能吃就吃 | `darkchess_rtp_sim.py` skill=2 |
| 熟手 | adept | 會避免被反吃 | `darkchess_rtp_sim.py` skill=4 |
| 大師 | master | 3-ply negamax + flip 啟發式 | `policy_baseline.py` |
| 挑戰 | challenger | Alpha-Beta(depth=4) + 期望值 flip + material/hidden_pool eval | `policy_v1.py` |
| 精英 | elite | 上述基礎 + belief-aware 威脅/機會/護將項 | `policy_v2_bayes.py` |

rookie/casual/adept 三級目前**不是**這個 repo 的研發對象，只是拿現成的弱玩家 policy 反過來當「難度更低的 NPC」使用；repo 真正迭代的是 master → challenger → elite 這條主線。

## NPC 決策邏輯演進

### baseline（`policy_baseline.py`）
3-ply negamax，flip 動作用啟發式（鄰接威脅 × 0.6 − 友軍支援 × 0.4 + 雜訊）估值，不算真正期望值。這是現況 HTML NPC 的行為，抽出來當作比較基準。

### v1 / challenger（`policy_v1.py`）
- Negamax → **Alpha-Beta**，同深度快 3–10 倍，可拉到 depth=4
- Move ordering（capture 依 rank 降冪）配合 alpha-beta cutoff
- **Flip 動作改算真正期望值**：暗棋池服從已知的 Categorical 分佈（非一般 POMDP 需要 particle filter 近似的情況——因為暗棋顏色種類是可精確列舉、精確計數的離散分佈），對 14 種可能結果加權平均，而非套用啟發式
- Evaluation：$`\text{eval} = W_M \cdot \Delta_{\text{material}} + W_H \cdot \text{hidden\_bias}`$，權重 $`W_M=1.0,\ W_H=0.5`$
- Root 層 flip 走期望值展開，但**不遞迴展開進 alpha-beta 樹**（避免 14 種結果分支讓樹失衡）

### v2 / elite（`policy_v2_bayes.py`）
在 v1 的 material/hidden_bias 之上，加入三項 belief-aware 分數。對我方明子 $`i`$（種類 $`k_i`$，rank 為 $`\text{rank}(k_i)`$）鄰接一顆暗棋格時的期望威脅：

```math
\text{threat} = \sum_{i \in \text{我方明子}} \sum_{j \in N(i) \cap \text{暗棋}} \text{rank}(k_i) \sum_{k'\,:\, \text{can\_capture}(k', k_i)} P(\text{opp}, k')
```

其中 $`P(\text{opp}, k')`$ 是「暗棋池裡還有一顆敵方 $`k'`$」的機率（暗棋池分佈精確已知，見上）。`belief_opportunity` 是對稱項（我方明子鄰接暗棋、若翻出可被我吃的敵子的期望收益），`general_at_risk` 則是將/帥被明子或高機率敵方卒威脅時的 0/1 極大 penalty。總評估函數：

```math
\text{eval}_2 = W_M \Delta_{\text{material}} + W_H\, \text{hidden\_bias} - W_T\, \Delta_{\text{threat}} + W_O\, \Delta_{\text{opportunity}} - W_G\, \Delta_{\text{gar}}
```

| 符號 | 常數 | 現值 | 備註 |
|---|---|---:|---|
| $`W_M`$ | `W_MATERIAL_V2` | 1.0 | |
| $`W_H`$ | `W_HIDDEN_BIAS_V2` | 0.5 | |
| $`W_T`$ | `W_BELIEF_THREAT_V2` | 0.20 | HL loop iter1 sweep 出的 sweet spot（原 0.30） |
| $`W_O`$ | `W_BELIEF_OPPORTUNITY_V2` | 0.15 | HL loop iter2 新增 |
| $`W_G`$ | `W_GENERAL_AT_RISK_V2` | 3.0 | HL loop iter2 新增 |

搜尋深度 `MAX_DEPTH_V2 = 3`（對齊 HTML 端 `V2_DEPTH`；depth=4 每手 400ms+ 且對 skill=3 玩家實測反而更弱，見 VERSION_LOG.md）。

## RTP 經濟模型與難度校準

這個遊戲不是單純比輸贏，而是每手棋都有虛擬「投入／賠付」：開局成本、翻棋成本、走棋成本會累加進 wagered；吃子依棋子 rank 給獎勵、贏局/和局有 bonus，累加進 payout。**RTP（Return To Player）** 是遊戲經濟設計的核心指標：

```math
\text{RTP} = \frac{\sum \text{payout}}{\sum \text{wagered}}
```

`harness/test_vs_weak.py::DEFAULT_PARAMS`：

```python
new_game_cost=20, flip_cost=2, move_cost=1,
capture_reward={"soldier": 4, "cannon": 5, "horse": 9, "chariot": 12,
                "elephant": 16, "advisor": 20, "general": 29},
win_bonus=30, lose_penalty=30, draw_bonus=50, draw_limit=60
```

NPC 的棋力（能不能贏/逼和）與經濟參數（capture_reward 給多少）共同決定最終 RTP，兩者要聯合校準，這也是為什麼這個 repo 同時養了「棋力研發」（policy_v1/v2）和「經濟校準」（calibrate_rtp.py）兩條線。

### 完整 RTP grid（N=30/格，move_cost=1，來源：`outputs_rtp_grid.md`）

> **2026-08-06 更新，已在 iter2 權重下重跑**（`harness/verify_rtp_monotonicity.py`，N=30/格，來源：`outputs_rtp_monotonicity.md`）：六個欄位現在都已反映 `W_BELIEF_THREAT_V2=0.20` 加上 iter2 新增的 `belief_opportunity` / `general_at_risk`。這份單次 N=30 的表格仍顯示下方發現 4 的雙峰異常，**但同一天用更嚴謹的 replicate 顯著性檢定（N=20/格 × 5 個獨立 replicate + 單尾 t-test）重測，發現統計上不顯著**——把這個表當成「確認的異常」之前，請先看已知限制。

| 玩家 skill \ NPC | rookie | casual | adept | master | challenger | elite |
|---|---:|---:|---:|---:|---:|---:|
| skill=1（隨機） | 110.2% | 36.2% | 33.3% | 29.8% | 20.8% | **21.4%** |
| skill=2（能吃就吃） | 377.6% | 217.7% | 145.6% | 68.2% | 50.3% | 49.0% |
| skill=3（吃最大） | 370.7% | 212.2% | 158.2% | 72.6% | **46.7%** | 53.1% |
| skill=4（避反吃） | 368.2% | 255.0% | 188.5% | **90.0%** | 59.9% | 65.2% |

**關鍵發現**：
1. rookie/casual/adept 三級對 skill≥2 玩家 RTP 都遠超 100%（145%–378%），經濟上「開賭場會破產」，目前只能當娛樂/教學模式
2. master（現況 HTML NPC）對 skill=4 玩家 = 90.0%，剛好落在 90–95% 目標下限
3. challenger 比 master 顯著更難：skill=3 玩家 RTP 從 72.6% → 46.7%，−26pp
4. **elite 在這份單次表格裡呈雙峰不對稱，但沒通過正式顯著性檢定**：對弱玩家（skill=1/2）比 challenger 更狠，這份表格裡對中強玩家（skill=3/4）反而比 challenger 寬鬆（skill=3：+6.4pp、skill=4：+5.2pp）。同一天用 `harness/verify_rtp_monotonicity.py` 的 replicate 模式（N=20/格 × 5 個獨立 replicate，單尾 t-test p<0.05 加上 5pp 門檻同時成立）重測，**沒有發現任何違反**：5 個 replicate 平均下來，skill=3 逆轉幅度縮到 +2.1pp，skill=4 甚至變號成 −1.4pp（elite 又變回比 challenger 狠，符合原本預期）。結論：單次 N=30 跑出來的「雙峰異常」很可能只是某次剛好抽到的取樣雜訊，不是真的結構性 bug——花力氣在 iter3 修它之前，先看已知限制
5. 對 master 以上難度，所有 skill 玩家勝率都是 **0%**，全靠 `draw_bonus` 撐 RTP；和局率隨玩家棋力上升而增加（skill=4 vs master 和局率 40%）

`baseline_s3_v5.txt` / `baseline_others.txt` 是更早、更大樣本（帶 95% CI）針對 master 單一難度跑的驗證，數字與上表 master 欄一致（如 skill=3 vs master：71.4% CI[70.0, 72.9] vs 上表 72.6%），可互相印證。

### 難度校準建議（`outputs_rtp_grid.md`）

| 難度 | 目前 skill=3 玩家 RTP | 建議目標 | 需要動作 |
|---|---:|---|---|
| rookie | 371% | 100–110% | capture_reward × 0.3，或加 `lose_penalty` |
| casual | 212% | 100–110% | capture_reward × 0.5 |
| adept | 158% | 95–105% | capture_reward × 0.65 |
| master | 73% | 88–95% | capture_reward × 1.25 |
| challenger | 47% | 82–90% | capture_reward × 1.75 |
| elite | 53% | 82–90% | capture_reward × 1.65 |

用 `calibrate_rtp.py` 對特定難度／玩家反解實際倍率（見下方指令）；**這些建議倍率目前都還沒有真的跑過驗證**（見已知限制）。

## HL Loop 開發方法論

「HL（Heuristic Learning）Loop」把每一輪權重/邏輯調整當成一次可驗證的實驗，而非憑感覺手調：

1. `harness/selfplay.py` 跑新舊 policy 對戰（或對弱玩家）
2. `harness/replay_export.py` 把「NPC 輸最慘」的 top-N 局面匯出成逐手 markdown
3. Coding agent 讀 markdown → 對 evaluator 該加/調哪一項提出假說
4. `harness/test_vs_weak.py` 對假說做權重 sweep 定量驗證
5. `tests/run_tests.py` 三層迴歸測試全過才允許 merge
6. `build_html.py --apply` 把新權重同步進 HTML
7. 記錄進 `VERSION_LOG.md`（diff + why + RTP 影響，誠實報告邊際 gain，不誇大）

**方法論上的一個關鍵轉折**：v1 vs baseline 對戰一度打成結構性和局（雙方都夠強、都不犯錯 → 20 局全和），直接拿「policy 互打勝率」當指標失真。後續改用「對一批固定強度的弱玩家 policy 的 RTP」當主要量化指標——這也是為什麼 harness 需要依賴 `darkchess_rtp_sim.py` 的 skill 1-4 弱玩家 policy 當「固定量尺」。

**已跑過兩輪迭代**（完整 sweep 表見 [VERSION_LOG.md](VERSION_LOG.md)）：
- **iter1**：`W_BELIEF_THREAT_V2` 對 {0, 0.05, 0.10, 0.15, 0.20, 0.30} 做 sweep（N=40/點），0.20 是 sweet spot（RTP 48.5% vs 0.30 的 53.5%）
- **iter2**：加 `belief_opportunity` + `general_at_risk`；`W_OPP` 對 skill=3/skill=4 各自的最適點不同（0.15 vs 0.25），屬多目標 trade-off、非單一最優解，選擇優先服務一般玩家（skill=3）的 0.15；誠實記錄邊際 gain 落在雜訊範圍內（±3–5pp @ N=25），但保留邏輯讓評估函數更完備

## 測試與迴歸驗證

`tests/run_tests.py` 三層，**新版 policy 改動後必須全數 pass 才能 merge**：

1. **Smoke**：10 個固定 seed × 3 個 policy × 200 plies，只驗不 crash（現況 30/30）
2. **Content**：`tests/content_cases.json` 5 個手工局面（開局全暗、吃子時機、護將、炮隔子、belief 項驗證）驗證 action 型態符合預期
3. **Python↔JS 行為等價**：`build_html.py --verify` 把 HTML 內嵌 JS 抽出丟進 Node 執行，與 Python 版在同一局面比對 action（現況 12/12 pass = 4 個非隨機局面 × 3 個 policy；`opening_all_hidden` 因兩邊 PRNG 不同無法比較，該案例的 JS 端會直接跳過)

## 快速開始

**系統需求**：
- Python 3.x（開發環境為 3.13，由 `__pycache__/*.cpython-313.pyc` 推斷；程式碼未用到 3.13 專屬語法，理論上相容更早版本但未逐一驗證）
- `numpy>=1.17`（`pip install -r requirements.txt` 安裝；需要這個下限是因為用到 `np.random.default_rng`）——只有 `harness/*`、`tests/*`、`calibrate_rtp.py` 這個工具層需要；`engine.py` / `policy_baseline.py` / `policy_v1.py` / `policy_v2_bayes.py` 四個核心模組零外部依賴（呼叫端自行傳入 `rng`）
- Node.js——只有 `build_html.py --verify` 與 `tests/run_tests.py` 第 3 層需要
- `darkchess_rtp_sim.py`、`darkchess_rtp_game.html` 已包含在本 repo 根目錄，clone 下來不需額外準備

```bash
# 安裝依賴
pip install -r requirements.txt

# 迴歸測試（merge 前必跑）
PYTHONUTF8=1 python tests/run_tests.py

# v1 vs baseline 對戰
PYTHONUTF8=1 python harness/selfplay.py 40 4      # N=40 局，depth=4

# 特定 NPC × 玩家的 RTP 快照
PYTHONUTF8=1 python harness/test_vs_weak.py 100 3  # N=100 局，v1 depth=3

# 完整 4×6 RTP grid（約 7 分鐘）
PYTHONUTF8=1 python harness/full_rtp_grid.py 30

# 跨難度 RTP 單調性檢查（Verifier 節點，N=30 約 10 分鐘；只挑錯不修）
PYTHONUTF8=1 python harness/verify_rtp_monotonicity.py 30 5.0     # N=30/格, tol=5.0pp，point-estimate 判定
PYTHONUTF8=1 python harness/verify_rtp_monotonicity.py 20 5.0 5   # 加 5 個獨立 replicate，單尾 t-test（p<0.05）
                                                                    # 要跟 tol_pp 門檻同時成立才算違反——實務顯著
                                                                    # + 統計顯著兩者都要過，不是單純把點估計跑大

# HL loop 第 2 步：匯出失敗場景給 coding agent 讀
PYTHONUTF8=1 python harness/replay_export.py 30

# 難度校準：找出讓 RTP 落進目標區間的 capture_reward 縮放倍率
PYTHONUTF8=1 python calibrate_rtp.py --npc challenger --player 3 --target 0.85 0.90

# 檢查 / 同步 Python 常數 → HTML JS 常數（寫入的是 repo 內的 darkchess_rtp_game.html 副本）
python build_html.py                 # dry-run 顯示 diff
python build_html.py --apply         # 實際寫入
python build_html.py --verify        # Python↔JS 行為等價驗證（需 Node.js）
```

Windows 上執行任何一支腳本都建議加 `PYTHONUTF8=1` 前綴，避免終端機用 cp950 讀輸出的中文字時噴 `UnicodeEncodeError`。

## 已知限制

1. **`darkchess_rtp_sim.py` 與 `engine.py` 邏輯重複**：`darkchess_rtp_sim.py` 是這個專案最初的原型（Monte Carlo RTP 模擬 + skill 1-5 弱玩家 policy 梯度的來源），`engine.py` 是後來抽出來給 `policy_v1`/`v2`/`harness` 共用的正規化版本。兩邊的 `legal_actions`/`apply_action`/`can_capture` 理論上該等價，但目前是兩份獨立程式碼（`engine.py` 檔頭註解也留了「將來 sim.py 也應該改成 `from engine import *`」的待辦），尚未合併，改規則時要記得兩邊都要動。
2. **elite（v2）看似的雙峰不對稱沒通過正式顯著性檢定——很可能是雜訊，不是真的 bug**：2026-08-06 先用單次 N=30（點估計，5pp 容許誤差）跑出 skill=3/4 逆轉 +6.4pp/+5.2pp，一度在本文件寫成「已確認」。同一天用 `harness/verify_rtp_monotonicity.py` 的 replicate 模式（N=20/格 × 5 個獨立 replicate + 單尾 t-test，p<0.05 加上 5pp 門檻同時成立，見上方 RTP grid 說明與 Roadmap 指令範例）重測，**發現零處違反**：5 個 replicate 平均後 skill=3 逆轉縮到 +2.1pp、skill=4 變號成 −1.4pp。教訓：單次 N=30 點估計不足以認定這是確認的結構性 bug——花力氣在 iter3「修」它之前，先用 replicate 模式重新驗證；也不要只看單次 `outputs_rtp_monotonicity.md` 快照就相信，要確認它是不是用 `n_replicates>=2` 跑的。（第二輪找小o review 這支 Verifier 腳本本身，抓到 t-test 虛無假設設錯——原本測「gap>0」而非「gap>tol_pp」——且每次執行約 60 次 pairwise 比較沒做多重比較校正，兩者都已修正；用修正後的邏輯重跑 N=20×5，一樣是零違反，「沒有真的 bug」這個結論在校正過的方法論下依然成立。）
3. **rookie/casual/adept 三級尚未做 RTP 校準**（skill≥2 玩家 RTP 145%–378%），且 `calibrate_rtp.py::get_npc()` 目前 `--npc` 只接受 `master`／`challenger` 兩個值，尚未擴充支援其餘四級。
4. **殘局測試是空白**：`tests/content_cases.json` 5 個 case 集中在開局/中盤，沒有明子數少、將帥直接對峙等殘局情境。
5. **RTP 校準建議尚未實跑驗證**：上方「難度校準建議」表列出的 capture_reward 縮放倍率都還沒有真的用 `calibrate_rtp.py` 跑過確認。

## 後續規劃

HL loop iter3 三個候選方向（尚未動工，見 `VERSION_LOG.md`「迭代方向的自我反省」）：

1. **Endgame table**：明子數 ≤ 10 時切換成「積極追殺、不避戰」策略，緩解殘局和局過多的問題
2. **反和局懲罰**：eval 加一項 $`-W_{\text{draw}} \times \text{no\_progress\_streak}`$，讓 NPC 主動避免拖入和局
3. **動態權重**：$`W_{\text{BELIEF\_THREAT\_V2}} = f(\text{revealed\_ratio})`$，開局保守、殘局轉為激進

其餘待辦：對 rookie/casual/adept/elite 實際跑 `calibrate_rtp.py` 校準、補殘局測試案例；未來任何 policy 改動後都應重跑 `harness/verify_rtp_monotonicity.py`，把跨難度 RTP 單調性當成跟 `tests/run_tests.py` 並列的回歸關卡。

## 授權

[MIT License](LICENSE)。
