# darkchess_npc

**Chinese version**: [README_chn.md](README_chn.md)

**NPC opponent R&D lab** for a browser-based Chinese Dark Chess (Banqi) game. Python serves as the decision-logic "truth source" for rapidly iterating on AI opponent strength and difficulty tiers and quantifying RTP (Return To Player) performance against players, before validated changes get synced into the production HTML/JS build.

> **What this is / isn't**: this folder's core value is **not** the game's UI/frontend — it's the offline R&D backend: the rules engine, six difficulty-tier AI policies, battle/calibration/testing tooling, and a pipeline that syncs Python-side decision logic and weights into the HTML. The playable game (`darkchess_rtp_game.html`, a single HTML file with inline JS) and the original weak-player simulation prototype (`darkchess_rtp_sim.py`) originally lived outside this folder at `C:\Users\roy\`; both have since been copied into this folder's root so the repo runs standalone after a clone.
>
> ⚠️ **Workflow note**: `build_html.py --apply` now reads/writes the in-repo copy of `darkchess_rtp_game.html`, and **no longer** syncs back to the original `C:\Users\roy\darkchess_rtp_game.html`. If you normally play the game by opening that original file directly, open the in-repo copy from now on instead, or manually copy the updated file back — the two won't stay in sync automatically.

**TL;DR**
- 6 difficulty tiers (rookie → elite), ranging from pure randomness to Bayesian belief-aware alpha-beta search
- The game's economy runs on RTP (payout / wagered); NPC strength and economic parameters must be calibrated jointly
- Development methodology is the "HL Loop": selfplay → export losing scenarios → propose a hypothesis → weight sweep → regression tests → sync to production → record
- A three-layer regression suite (smoke / hand-crafted positions / Python↔JS behavioral equivalence) guards every weight or logic change

---

## Rules of Chinese Dark Chess (Banqi), briefly

An 8×4 board (32 squares), 16 pieces per side across 7 kinds, all starting face-down ("dark") at the beginning of the game. Piece kinds ranked by strength:

| Rank | Kind | Count/side |
|---:|---|---:|
| 7 | general | 1 |
| 6 | advisor | 2 |
| 5 | elephant | 2 |
| 4 | chariot | 2 |
| 3 | horse | 2 |
| 2 | cannon | 2 |
| 1 | soldier | 5 |

Capture rule (`engine.py::can_capture`):

```math
\text{can\_capture}(a, d) =
\begin{cases}
\text{True} & a = \text{soldier},\ d = \text{general} \quad\text{(the one exception: a soldier can capture the general)} \\
\text{False} & a = \text{general},\ d = \text{soldier} \quad\text{(the general cannot capture a soldier)} \\
\text{rank}(a) \ge \text{rank}(d) & \text{otherwise}
\end{cases}
```

Other rules:
- **Flip**: revealing any face-down piece counts as a move; a player's side (red/black) is decided dynamically by **whichever color their first flip reveals**, not assigned in advance
- **Movement**: every piece (cannon included) moves one step to an adjacent empty square for a non-capturing move — no sliding
- **Cannon captures**: along a straight line, exactly one piece (revealed or hidden, either side) acts as the "screen"; the very next piece after the screen can be captured only if it is **revealed and belongs to the opponent** (the standard Chinese-chess cannon rule) — anything else in that slot and the capture doesn't apply
- **Draw**: `draw_limit` (default 60) consecutive plies with no flip or capture → declared a draw

## Architecture: Python truth source ↔ browser JS

```
engine.py (rules engine / truth source)
   │
   ├─ policy_baseline.py   (tier: master)
   ├─ policy_v1.py         (tier: challenger)
   └─ policy_v2_bayes.py   (tier: elite)
          │
          ▼
   harness/*  ── selfplay.py / full_rtp_grid.py / test_vs_weak.py / replay_export.py
          │
          ▼
   VERSION_LOG.md  ── HL loop iteration log (read replay → propose hypothesis → weight sweep → regression tests)
          │  weight adjustments feed back
          ▼
   policy_v1.py / policy_v2_bayes.py constants updated
          │
          ▼
   build_html.py --apply  ──sync constants──▶  darkchess_rtp_game.html (in-repo working copy)
          │                                          │
          ▼                                          │
   build_html.py --verify  ◀──behavioral equivalence── tests/gen_js_actions.js
```

`build_html.py` is **not** a full Python→JS transpiler (too much engineering effort for too little payoff); it does two things:
1. Regex-extracts the weight constants listed in `SYNC_MAP` from the Python files and writes them back into the matching JS `const` in the HTML
2. Runs both the Python policies and the JS policies (script pulled out of the HTML and executed under Node) against the hand-crafted positions in `tests/content_cases.json`, diffing actions one by one to confirm the two sides behave identically

## Folder structure

```
engine.py                     Rules engine (board representation, legal_actions, apply_action, hidden-pool marginalization)
policy_baseline.py            master: 3-ply negamax + flip heuristic (Python mirror of the current live HTML NPC)
policy_v1.py                  challenger: Alpha-Beta + SEE backstop + expected-value flip + material/hidden_pool eval
policy_v2_bayes.py            elite: v1 plus belief_threat / belief_opportunity / general_at_risk
build_html.py                 Syncs Python weight constants → HTML JS constants; --verify checks behavioral equivalence
calibrate_rtp.py              Grid-searches a capture_reward scaling factor for a given tier × player skill × target RTP
darkchess_rtp_sim.py          The project's original RTP Monte Carlo simulation prototype; source of the rookie/casual/adept
                               weak-player policies (skill 1/2/4) and the master reference (skill=5); its docstring holds
                               the original rules/RTP/timeout assumptions
darkchess_rtp_game.html       Working copy of the production game (single HTML file with inline JS); build_html.py
                               reads/writes this copy, not the original live file
VERSION_LOG.md                Diff + rationale + RTP impact for every evaluator iteration (append-only, chronological)
outputs_rtp_grid.md           Full RTP grid across 4 player skills × 6 NPC tiers, plus calibration suggestions
replay_v2_vs_skill3.md        HL loop artifact: move-by-move transcripts of elite's worst top-5 games vs. a skill=3 player
full_grid.log / baseline_*.txt  RTP measurement logs (including a larger-sample, 95%-CI validation run for master; the
                               ckpt field in the CI files is the rate at which the player hit the "still there?" idle
                               prompt, purely UX telemetry with no effect on the outcome — see darkchess_rtp_sim.py)

harness/
  selfplay.py                  Plays two policies against each other; reports win/draw rate and average game length
  test_vs_weak.py               Quantifies RTP/win rate for a policy vs. a weak player (skill 1-4), using the DEFAULT_PARAMS economy
  full_rtp_grid.py              Batch-runs the full 4×6 RTP grid, writes outputs_rtp_grid.md
  replay_export.py              HL loop step 3: exports the top-N worst-RTP games as readable markdown

tests/
  run_tests.py                  Entry point for the three-layer regression suite (smoke / content / Python↔JS equivalence)
  content_cases.json             5 hand-crafted positions (opening all-hidden, capture timing, general safety, cannon screen, belief terms)
  gen_python_actions.py         Runs the Python policies against content_cases.json → python_actions.json
  gen_js_actions.js             Extracts the inline JS from darkchess_rtp_game.html into Node → js_actions.json

.recall/                        Claude Code's "recall" skill session working memory (not project documentation, see note below)
```

## Six difficulty tiers

| Menu label | Internal id | Decision logic | Source |
|---|---|---|---|
| Rookie | rookie | Pure random | `darkchess_rtp_sim.py` skill=1 |
| Casual | casual | Captures whatever it can | `darkchess_rtp_sim.py` skill=2 |
| Adept | adept | Avoids being recaptured | `darkchess_rtp_sim.py` skill=4 |
| Master | master | 3-ply negamax + flip heuristic | `policy_baseline.py` |
| Challenger | challenger | Alpha-Beta(depth=4) + expected-value flip + material/hidden_pool eval | `policy_v1.py` |
| Elite | elite | The above, plus belief-aware threat/opportunity/general-safety terms | `policy_v2_bayes.py` |

rookie/casual/adept are **not** actively developed in this repo — they're existing weak-player policies repurposed as "lower-tier NPCs." The actual R&D line this repo iterates on is master → challenger → elite.

## NPC decision logic, generation by generation

### baseline (`policy_baseline.py`)
3-ply negamax; flip actions are scored with a heuristic (adjacent-threat × 0.6 − friendly-support × 0.4 + noise) rather than a true expectation. This mirrors the current live HTML NPC's behavior and serves as the comparison baseline.

### v1 / challenger (`policy_v1.py`)
- Negamax → **Alpha-Beta**: 3–10× faster at the same depth, enough headroom to reach depth=4
- Move ordering (captures sorted by rank, descending) to make alpha-beta cutoffs effective
- **Flip actions now use a true expected value**: the hidden pool follows a known Categorical distribution (unlike the general POMDP case, which needs particle-filter approximation — here the pool of hidden piece colors/kinds is exactly enumerable and countable), so the 14 possible outcomes are weighted and averaged rather than scored by heuristic
- Evaluation: $`\text{eval} = W_M \cdot \Delta_{\text{material}} + W_H \cdot \text{hidden\_bias}`$, with $`W_M=1.0,\ W_H=0.5`$
- The root-level flip still uses expectation expansion, but is **not** recursively expanded inside the alpha-beta tree (to avoid unbalancing the tree with 14 outcome branches)

### v2 / elite (`policy_v2_bayes.py`)
On top of v1's material/hidden_bias, three belief-aware terms are added. For one of our revealed pieces $`i`$ (kind $`k_i`$, rank $`\text{rank}(k_i)`$) adjacent to a hidden square, the expected threat is:

```math
\text{threat} = \sum_{i \in \text{our revealed pieces}} \sum_{j \in N(i) \cap \text{hidden}} \text{rank}(k_i) \sum_{k'\,:\, \text{can\_capture}(k', k_i)} P(\text{opp}, k')
```

where $`P(\text{opp}, k')`$ is the probability that the hidden pool still contains an opponent piece of kind $k'$ (the hidden-pool distribution is known exactly, as above). `belief_opportunity` is the symmetric term (the expected gain from our revealed pieces adjacent to hidden squares that might flip into a capturable enemy piece), and `general_at_risk` is a large 0/1 penalty applied when the general is threatened by a revealed piece or a high-probability enemy soldier. The full evaluation function:

```math
\text{eval}_2 = W_M \Delta_{\text{material}} + W_H\, \text{hidden\_bias} - W_T\, \Delta_{\text{threat}} + W_O\, \Delta_{\text{opportunity}} - W_G\, \Delta_{\text{gar}}
```

| Symbol | Constant | Current value | Note |
|---|---|---:|---|
| $`W_M`$ | `W_MATERIAL_V2` | 1.0 | |
| $`W_H`$ | `W_HIDDEN_BIAS_V2` | 0.5 | |
| $`W_T`$ | `W_BELIEF_THREAT_V2` | 0.20 | Sweet spot from HL loop iter1's sweep (was 0.30) |
| $`W_O`$ | `W_BELIEF_OPPORTUNITY_V2` | 0.15 | Added in HL loop iter2 |
| $`W_G`$ | `W_GENERAL_AT_RISK_V2` | 3.0 | Added in HL loop iter2 |

Search depth is `MAX_DEPTH_V2 = 3` (matches the HTML side's `V2_DEPTH`; depth=4 costs 400ms+ per move and empirically made the NPC *weaker* against skill=3 players — see VERSION_LOG.md).

## RTP economy model and difficulty calibration

This isn't a plain win/lose game — every move carries a virtual "wager/payout": opening cost, flip cost, and move cost accumulate into wagered; captures pay out by piece rank, and wins/draws carry bonuses that accumulate into payout. **RTP (Return To Player)** is the core metric driving the game's economic design:

```math
\text{RTP} = \frac{\sum \text{payout}}{\sum \text{wagered}}
```

`harness/test_vs_weak.py::DEFAULT_PARAMS`:

```python
new_game_cost=20, flip_cost=2, move_cost=1,
capture_reward={"soldier": 4, "cannon": 5, "horse": 9, "chariot": 12,
                "elephant": 16, "advisor": 20, "general": 29},
win_bonus=30, lose_penalty=30, draw_bonus=50, draw_limit=60
```

NPC strength (whether it can win or force a draw) and economic parameters (how generous capture_reward is) jointly determine the final RTP — which is why this repo maintains both a "strength R&D" line (policy_v1/v2) and an "economic calibration" line (calibrate_rtp.py).

### Full RTP grid (N=30/cell, move_cost=1, source: `outputs_rtp_grid.md`)

> **Updated 2026-08-06, re-run under iter2's weights** (`harness/verify_rtp_monotonicity.py`, N=30/cell, source: `outputs_rtp_monotonicity.md`): all six columns now reflect `belief_opportunity` / `general_at_risk` on top of `W_BELIEF_THREAT_V2=0.20`. This single-run table still shows the crossover pattern in finding #4 below, **but a same-day properly-replicated re-check (N=20/cell × 5 independent replicates, one-sided t-test) found it is NOT statistically significant** — see Known Limitations before treating the numbers below as a confirmed bug.

| Player skill \ NPC | rookie | casual | adept | master | challenger | elite |
|---|---:|---:|---:|---:|---:|---:|
| skill=1 (random) | 110.2% | 36.2% | 33.3% | 29.8% | 20.8% | **21.4%** |
| skill=2 (captures anything) | 377.6% | 217.7% | 145.6% | 68.2% | 50.3% | 49.0% |
| skill=3 (captures the biggest) | 370.7% | 212.2% | 158.2% | 72.6% | **46.7%** | 53.1% |
| skill=4 (avoids recapture) | 368.2% | 255.0% | 188.5% | **90.0%** | 59.9% | 65.2% |

**Key findings**:
1. rookie/casual/adept all run RTP far above 100% against skill≥2 players (145%–378%) — "the house would go broke" economically; for now these three tiers only work as casual/practice modes
2. master (the current live HTML NPC) lands at 90.0% against skill=4 players — right at the lower bound of the intended 90–95% target
3. challenger is a clear step up from master: RTP against skill=3 players drops from 72.6% → 46.7%, a −26pp swing
4. **elite appears to show a crossover pattern in this single-run table, but it does not survive a proper significance test**: harsher than challenger against weak players (skill=1/2), apparently more lenient than challenger against mid-to-strong players (skill=3/4) — skill=3: +6.4pp, skill=4: +5.2pp in this one N=30 run. A same-day re-check with `harness/verify_rtp_monotonicity.py`'s replicated mode (N=20/cell × 5 independent replicates, one-sided t-test p<0.05 required on top of the 5pp floor) found **no significant violation anywhere**: averaged over 5 independent replicates, skill=3's gap shrank to +2.1pp and skill=4's gap flipped sign to −1.4pp (elite back to being harsher, as expected). Conclusion: the single-run "crossover" was very likely sampling noise from one unlucky/lucky seed, not a real structural bug — see Known Limitations for why this matters before spending iter3 effort chasing it
5. Against master and above, every player skill level has a **0% win rate**; RTP is sustained entirely by `draw_bonus`, and the draw rate climbs as player skill increases (40% draws for skill=4 vs. master)

`baseline_s3_v5.txt` / `baseline_others.txt` are an earlier, larger-sample (95% CI) validation run focused on master alone; the numbers agree with the master column above (e.g. skill=3 vs. master: 71.4% CI[70.0, 72.9] vs. 72.6% above), which cross-checks consistently.

### Calibration recommendations (`outputs_rtp_grid.md`)

| Tier | Current skill=3 RTP | Target | Action needed |
|---|---:|---|---|
| rookie | 371% | 100–110% | capture_reward × 0.3, or raise `lose_penalty` |
| casual | 212% | 100–110% | capture_reward × 0.5 |
| adept | 158% | 95–105% | capture_reward × 0.65 |
| master | 73% | 88–95% | capture_reward × 1.25 |
| challenger | 47% | 82–90% | capture_reward × 1.75 |
| elite | 53% | 82–90% | capture_reward × 1.65 |

Use `calibrate_rtp.py` to solve for the actual multiplier for a given tier/player (see commands below); **none of these suggested multipliers have actually been run and confirmed yet** (see Known Limitations).

## HL Loop development methodology

The "HL (Heuristic Learning) Loop" treats every round of weight/logic tuning as a verifiable experiment rather than a gut-feel adjustment:

1. `harness/selfplay.py` runs the new policy against the old one (or against a weak player)
2. `harness/replay_export.py` exports the top-N games where the NPC lost worst, as move-by-move markdown
3. The coding agent reads the markdown and proposes a hypothesis for what to add or adjust in the evaluator
4. `harness/test_vs_weak.py` runs a weight sweep to quantitatively test the hypothesis
5. `tests/run_tests.py`'s three-layer regression suite must pass completely before merging
6. `build_html.py --apply` syncs the new weights into the HTML
7. The change is recorded in `VERSION_LOG.md` (diff + rationale + RTP impact, reporting marginal gains honestly rather than overselling them)

**A key methodological pivot**: v1 vs. baseline matches once collapsed into a structural draw (both policies strong and careful enough to draw 20 games straight) — head-to-head win rate between policies turned out to be a misleading metric once both sides get strong. The project switched to "RTP against a fixed roster of weak-player policies" as the primary quantitative metric instead — which is also why the harness depends on `darkchess_rtp_sim.py`'s skill 1-4 weak-player policies as a fixed yardstick.

**Two iterations completed so far** (full sweep tables in [VERSION_LOG.md](VERSION_LOG.md)):
- **iter1**: swept `W_BELIEF_THREAT_V2` over {0, 0.05, 0.10, 0.15, 0.20, 0.30} (N=40/point); 0.20 was the sweet spot (RTP 48.5% vs. 53.5% at 0.30)
- **iter2**: added `belief_opportunity` + `general_at_risk`; `W_OPP` has different optima for skill=3 vs. skill=4 (0.15 vs. 0.25) — a genuine multi-objective trade-off with no single best value, resolved in favor of serving the more general skill=3 player at 0.15; the marginal gain was honestly reported as falling within noise (±3–5pp @ N=25), though the logic was kept since it makes the evaluation function more complete

## Testing and regression strategy

`tests/run_tests.py` runs three layers; **every policy change must pass all of them before merging**:

1. **Smoke**: 10 fixed seeds × 3 policies × 200 plies, checking only that nothing crashes (currently 30/30)
2. **Content**: 5 hand-crafted positions in `tests/content_cases.json` (opening all-hidden, capture timing, general safety, cannon screen, belief-term validation), checking that the resulting action type matches expectations
3. **Python↔JS behavioral equivalence**: `build_html.py --verify` extracts the inline JS from the HTML, runs it under Node, and diffs its actions against the Python policies on the same positions (currently 12/12 pass = 4 non-random positions × 3 policies; `opening_all_hidden` is skipped on the JS side since the two PRNGs aren't comparable)

## Getting started

**Requirements**:
- Python 3.x (developed against 3.13, inferred from `__pycache__/*.cpython-313.pyc`; no 3.13-specific syntax is used, so earlier versions should work in theory, though this hasn't been individually verified)
- `numpy>=1.17` (`pip install -r requirements.txt`; the floor is set by the `np.random.default_rng` API) — needed only by the `harness/*`, `tests/*`, and `calibrate_rtp.py` tooling layer; the four core modules (`engine.py` / `policy_baseline.py` / `policy_v1.py` / `policy_v2_bayes.py`) have zero external dependencies (callers pass in their own `rng`)
- Node.js — needed only for `build_html.py --verify` and layer 3 of `tests/run_tests.py`
- `darkchess_rtp_sim.py` and `darkchess_rtp_game.html` are already included at the repo root — nothing extra to set up after cloning

```bash
# Install dependencies
pip install -r requirements.txt

# Regression suite (required before merging)
PYTHONUTF8=1 python tests/run_tests.py

# v1 vs. baseline match
PYTHONUTF8=1 python harness/selfplay.py 40 4      # N=40 games, depth=4

# RTP snapshot for a specific NPC × player pairing
PYTHONUTF8=1 python harness/test_vs_weak.py 100 3  # N=100 games, v1 at depth=3

# Full 4×6 RTP grid (~7 minutes)
PYTHONUTF8=1 python harness/full_rtp_grid.py 30

# Cross-tier RTP monotonicity check (Verifier node, ~10 minutes at N=30; flags but doesn't fix)
PYTHONUTF8=1 python harness/verify_rtp_monotonicity.py 30 5.0     # N=30/cell, tol=5.0pp, point-estimate only
PYTHONUTF8=1 python harness/verify_rtp_monotonicity.py 20 5.0 5   # + 5 independent replicates, one-sided t-test (p<0.05)
                                                                    # required on top of the tol_pp floor — practical AND
                                                                    # statistical significance, not just a bigger point estimate

# HL loop step 2: export losing scenarios for the coding agent to read
PYTHONUTF8=1 python harness/replay_export.py 30

# Difficulty calibration: find the capture_reward scaling factor that hits a target RTP band
PYTHONUTF8=1 python calibrate_rtp.py --npc challenger --player 3 --target 0.85 0.90

# Check / sync Python constants → HTML JS constants (writes to the in-repo darkchess_rtp_game.html copy)
python build_html.py                 # dry-run, shows the diff
python build_html.py --apply         # actually writes the change
python build_html.py --verify        # Python↔JS behavioral equivalence check (needs Node.js)
```

On Windows, prefix any script with `PYTHONUTF8=1` to avoid a `UnicodeEncodeError` when the terminal tries to read the Chinese-language output as cp950.

## Known limitations

1. **`darkchess_rtp_sim.py` and `engine.py` duplicate rules logic**: `darkchess_rtp_sim.py` is this project's original prototype (source of the Monte Carlo RTP simulation and the skill 1-5 weak-player policy ladder); `engine.py` was later extracted as the normalized version shared by `policy_v1`/`v2`/`harness`. The two `legal_actions`/`apply_action`/`can_capture` implementations should be equivalent in principle, but they're currently two separate codebases (`engine.py`'s header comment even notes the pending TODO that `sim.py` should eventually become `from engine import *` too) — they haven't been merged, so any rules change needs to be made in both places.
2. **elite (v2)'s apparent crossover pattern did NOT survive a proper significance test — likely noise, not a real bug**: a single N=30 run on 2026-08-06 (point-estimate only, 5pp tolerance) showed skill=3/4 crossover gaps of +6.4pp/+5.2pp and was initially written up here as "confirmed." A same-day follow-up using `harness/verify_rtp_monotonicity.py`'s replicated mode (N=20/cell × 5 independent replicates + one-sided t-test, p<0.05 required on top of the 5pp floor — see the Roadmap command examples) found **zero significant violations**: averaged over 5 replicates, the skill=3 gap shrank to +2.1pp and the skill=4 gap flipped sign to −1.4pp. Lesson: a single point-estimate run at N=30 is not enough evidence to call this a confirmed structural bug — don't spend iter3 effort "fixing" it without re-running the replicated check first, and don't trust a single-run `outputs_rtp_monotonicity.md` snapshot without checking whether it used `n_replicates>=2`. (A second Codex review of the verifier script itself found the initial t-test was checking the wrong null hypothesis — `gap > 0` instead of `gap > tol_pp` — and wasn't correcting for the ~60 pairwise comparisons per run; both were fixed, and re-running N=20×5 with the corrected test still found zero violations, so the "no real bug" conclusion holds under the corrected methodology too.)
3. **rookie/casual/adept haven't been RTP-calibrated yet** (145%–378% RTP against skill≥2 players), and `calibrate_rtp.py::get_npc()` currently only accepts `master` or `challenger` for `--npc` — it hasn't been extended to the other four tiers.
4. **Endgame test coverage is empty**: all 5 cases in `tests/content_cases.json` are opening/midgame positions; nothing covers low-piece-count endgames or direct general-vs-general standoffs.
5. **The RTP calibration recommendations haven't actually been run**: the capture_reward scaling factors in the table above haven't been verified with `calibrate_rtp.py` yet.

## Roadmap

Three candidate directions for HL loop iter3 (not started yet, see "Self-reflection on iteration direction" in `VERSION_LOG.md`):

1. **Endgame table**: switch to an "aggressively hunt, don't avoid combat" strategy once the revealed-piece count drops to ≤ 10, to reduce excessive endgame draws
2. **Anti-draw penalty**: add $`-W_{\text{draw}} \times \text{no\_progress\_streak}`$ to the evaluation, so the NPC actively avoids being dragged into a draw
3. **Dynamic weighting**: $`W_{\text{BELIEF\_THREAT\_V2}} = f(\text{revealed\_ratio})`$ — conservative in the opening, more aggressive in the endgame

Other pending items: actually run `calibrate_rtp.py` calibration for rookie/casual/adept/elite, add endgame test cases, and re-run `harness/verify_rtp_monotonicity.py` after any future policy change (rookie–elite RTP monotonicity is no longer just a one-off check — treat it as a regression gate alongside `tests/run_tests.py`).

## License

[MIT License](LICENSE).
