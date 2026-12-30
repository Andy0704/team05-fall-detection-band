# Session 4 計畫：不接電腦收資料（tuning set）— 2026-12-29

受試者代號：今天 = **S2**（11 月 session 2–3 的受試者 = S1）。不寫名字。
韌體：`75d91df`（規則 v2 不變，板上記錄 PSRAM → flash）。
**今天全部是 tuning set**：之後規則會改，最終成效要用定版韌體另外錄 held-out。
動作順序和標籤**在錄之前定好（本檔案）**，錄完不得改標籤；只能在備註記錄異常（例如猶豫、沒躺平）。

## 安全（CLAUDE.md、課程規定）
- 只倒在厚墊子上，控制性動作，**旁邊一定要有人**；不從高處、不真摔。
- 旁邊沒人時只做非跌倒動作（坐、躺、跪躺、彎腰、跳、走）。
- 任何人覺得不安全就停。

## 每一次試驗的流程
1. 站好 → **短按一下**按鈕（短嗶）＝這次試驗的開始標記。
2. 站著不動約 **5 秒**。
3. 做動作。
4. 跌倒或躺下類：最後姿勢**完全躺平、不動 12 秒**（背／側／趴依方向）。
   其他動作：做完後站著或坐著不動約 5 秒。
5. 若警報響，旁人按按鈕取消（不算標記）。起身，進下一個。
6. 記錄員在紙上寫：試驗編號、有沒有響、異常備註。

## 分段（每段結束：長按 3 秒存檔 → 接電腦匯出檢查 → 清空）
每段做完就匯出，萬一斷電也只損失一段，而且第一段做完可先檢查資料品質。

### 第 1 段（約 12 分鐘，12 個標記）
| # | 標籤 | 說明 |
|---|---|---|
| 1 | stand-still | 自然站立不動 30 秒（量站姿參考，給改良 A） |
| 2 | fall-backward | 向後倒在墊上，躺平 |
| 3 | sit-down | 快速坐到椅子上 |
| 4 | fall-right | 向右側倒，右側躺 |
| 5 | jump | 原地跳一下 |
| 6 | fall-left | 向左側倒，左側躺 |
| 7 | lie-down | 刻意、正常速度躺到墊上（背躺） |
| 8 | fall-forward | 向前倒（膝/手先著地也可），趴平 |
| 9 | bend-pick | 彎腰撿地上的東西再站起 |
| 10 | sit-down | 快速坐到椅子上 |
| 11 | kneel-lie | 先跪下，再慢慢側躺 |
| 12 | jump | 原地跳一下 |

`--activity stand-still,fall-backward,sit-down,fall-right,jump,fall-left,lie-down,fall-forward,bend-pick,sit-down,kneel-lie,jump`

### 第 2 段（約 12 分鐘，11 個標記）— 方向順序換過
| # | 標籤 |
|---|---|
| 1 | fall-left |
| 2 | sit-down |
| 3 | fall-forward |
| 4 | lie-down |
| 5 | fall-backward |
| 6 | bend-pick |
| 7 | fall-right |
| 8 | sit-floor（快速坐到地墊上，不躺） |
| 9 | jump |
| 10 | kneel-lie |
| 11 | sit-down |

`--activity fall-left,sit-down,fall-forward,lie-down,fall-backward,bend-pick,fall-right,sit-floor,jump,kneel-lie,sit-down`

### 第 3 段（約 15 分鐘，12 個標記）
| # | 標籤 |
|---|---|
| 1 | fall-right |
| 2 | jump |
| 3 | fall-backward |
| 4 | sit-down |
| 5 | fall-forward |
| 6 | lie-down |
| 7 | fall-left |
| 8 | bend-pick |
| 9 | sit-floor |
| 10 | lie-down |
| 11 | walk（連續正常走路 2 分鐘，按一下開始） |
| 12 | stand-still（站立不動 30 秒） |

`--activity fall-right,jump,fall-backward,sit-down,fall-forward,lie-down,fall-left,bend-pick,sit-floor,lie-down,walk,stand-still`

### 第 4 段（選做，體力夠才做；約 8 分鐘）
fall-forward, fall-backward, fall-left, fall-right, stairs（上下樓梯一趟，若有）。
沒有樓梯就把 stairs 拿掉、照實匯出。

`--activity fall-forward,fall-backward,fall-left,fall-right,stairs`

## 預計總數（1、2、3 段）
| 類別 | 次數 |
|---|---|
| 跌倒（後/右/左/前） | 12（各 3），做第 4 段則 16 |
| 快速坐椅 | 5 |
| 刻意躺下 | 4 |
| 跪下再躺 | 2 |
| 快速坐地 | 2 |
| 跳 | 4 |
| 彎腰撿物 | 3 |
| 走路 2 分鐘 | 1 |
| 站立不動 30 秒 | 2 |

## 出錯時
- 忘了按標記或多按：照實寫在紙上，匯出時標記數不符就不會自動產生試驗表，再依紙本手動對。
- 某次動作做壞（例如沒躺平）：**不要重按、不要補做插隊**，在紙上備註，照順序繼續。
- 中途斷電：該段未存的資料遺失，那一段整段重做並備註。
