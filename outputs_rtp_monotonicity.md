# RTP 單調性檢查（Verifier 節點）
N=20/cell x 5 replicate(s), tol=5.0pp, 產生於 2026-08-06 16:35:08

只挑錯不改 policy——發現違反時，由對應 tier 自己的 HL Loop 決定怎麼調整。

## RTP grid（跨 replicate 平均）
| 玩家 skill \ NPC | rookie | casual | adept | master | challenger | elite |
|---|---|---|---|---|---|---|
| skill=1 | 113.9% | 46.2% | 43.4% | 29.6% | 22.5% | 20.4% |
| skill=2 | 366.5% | 174.7% | 129.2% | 72.2% | 52.0% | 53.0% |
| skill=3 | 370.6% | 175.6% | 143.1% | 72.9% | 51.1% | 53.2% |
| skill=4 | 370.1% | 208.0% | 172.1% | 92.8% | 62.6% | 61.2% |

## 單調性檢查結果
通過：所有玩家 skill 在容許誤差 5.0pp + t-test p<0.05的判準下維持預期單調排序。