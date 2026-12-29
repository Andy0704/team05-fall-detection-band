# 規則改良 A/B 提案（請團隊今天決定）— 2026-12-29

背景：板上規則 v2（firmware 4bd243c）在兩次試跌 0/16 偵測、0/4 誤報，全部卡在
free-fall 階段（< 0.4 g 需連續 ≥ 50 ms，實際只有 0–80 ms）。期末影片需要「跌倒 → 警報」
一鏡到底，所以規則必須先能觸發。完整診斷見 `docs/diagnosis/2026-11-17_fall-rule-diagnosis.md` §6。

**以下全部是模擬（`tools/simulate_rule.py`，與板子在兩份 log 上 100% 一致），只用 tuning set。**

## 兩個改良

- **B：撞擊前「最近低點」取代 free-fall 持續時間。** 記住最後一次 SVM < `LOWPOINT_G`
  的時間；SVM 超過 `IMPACT_THRESHOLD_G` 時，若低點在 `LOWPOINT_WINDOW_MS` 內就算撞擊，
  進入原本的 SETTLE → 靜止 → 傾斜流程。只多一個時間戳，不用 buffer。
  移除 FREE_FALL / IMPACT_WAIT 兩個狀態，`FREEFALL_*`、`IMPACT_WINDOW_MS` 不再使用。
- **A：傾斜角改用「本人站姿」當參考。** 角度 = 目前加速度與站立重力向量
  (−0.932, 0.061, 0.269) g 的夾角（站立量測：
  `data/raw/2026-11-17_onbody-pilot/2026-11-17_standing-still_axis-verify.log`），不再用 −ax。

## 結果（falls 偵測 / 非跌倒誤報）

來源：`tools/sweep_rule_ab.py` → `data/processed/2026-12-29_rule-AB-sweep_sessions2-3.txt`；
逐筆原因：`tools/trace_rule_ab.py` → `data/processed/2026-12-29_rule-AB-trace_sessions2-3.txt`

| 版本 | Session 2 跌倒 | Session 2 原地蹲下 | Session 3 跌倒 | Session 3 坐下+躺下 |
|---|---|---|---|---|
| v2 板上現況 | 0/8 | 0/2 | 0/8 | 0/2 |
| B（< 0.7 g, 1 s）, timeout 6 s | 2/8 | 0/2 | 5/8 | 0/2 |
| **B（< 0.6 g, 1 s）, timeout 10 s** | **2/8** | **0/2** | **6/8** | **0/2** |
| B（< 0.7 g, 1 s）, timeout 10 s | 2/8 | 0/2 | 6/8 | 1/2（躺下誤報） |
| A+B（任何上述設定） | 與 B 相同 | 與 B 相同 | 與 B 相同 | 與 B 相同 |

- Session 2 只有 2/8：那次受試者沒有完全躺平（躺姿傾斜 < 60°），不是 B 的問題。
- Session 3 撞擊前 1 s 最低 SVM：跌倒 0.06–0.60 g，坐下 0.74 g，躺下 0.64 g。
  `LOWPOINT_G` = 0.6 g 剛好在中間，**兩邊各只差 0.04 g，n 很小，有過度擬合風險**，
  要用今天新收的資料再確認。
- 仍漏掉的 2 筆（Session 3）：#4 前跌最大 SVM 1.96 g（< 2.5 g，沒有「撞擊」）；
  #8 前跌 10 s 內一直沒有連續靜止 2 s（受試者趴著還在動）。
- **A 在目前資料上沒有改變任何結果**，但增加安全邊際：躺姿時坐下 42° → 26°、
  前跌 #8 58° → 72°。代價是站姿參考跟著「綁帶位置」走，換位置要重量一次。

## 建議

1. **採用 B**（`LOWPOINT_G` = 0.6 g、`LOWPOINT_WINDOW_MS` = 1000 ms，來源：本次 tuning set），
   並把 `INACTIVITY_TIMEOUT_MS` 6 s → 10 s（同一來源）。這是讓影片能拍到警報的必要改動。
2. **A 可選**：建議一起採用（成本低、給前跌和坐下更多邊際），但如果團隊想少改一點，只做 B 也可以。
3. 今天新收的資料先跑同一套模擬再定案（`LOWPOINT_G` 可能要微調），定案後才改韌體、
   之後再錄 held-out 試驗與 10 分鐘測試。

## 限制

一位受試者、引導式跌倒（USB 線拴著）、墊子比地板軟、樣本數小（16 跌倒、4 非跌倒），
而且全部是 tuning set — 這些數字**不能**當最終成效報告，最終成效要用 held-out 試驗。

## 決議（2026-12-29，團隊）

**採用 B，不採用 A。** 依據：加入 session 4（受試者 S2，16 跌倒／25 非跌倒）後，
`tools/summarize_variants.py` → `data/processed/2026-12-29_rule-variants_S1-S2.txt`：

| 版本 | S1 跌倒 | S1 誤報 | S2 跌倒 | S2 誤報 |
|---|---|---|---|---|
| 板上 v2 | 0/16 | 0/4 | 2/16 | 0/25 |
| B < 0.6 g, timeout 10 s | 8/16 | 0/4 | 11/16 | 1/25 |
| B < 0.7 g, timeout 10 s | 8/16 | 1/4 | 13/16 | 1/25 |
| A + B | 與 B 相同 | | | |

`LOWPOINT_G` 在 2026-12-30 加入第三位受試者（S3）資料後決定，之後韌體定版。
