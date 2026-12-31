# 海天線 Horizon｜台海風險監測

台灣周邊海空活動、航運與金融市場的觀測網站。僅供內部參考，非商業用途，非投資建議。

- 網站：https://gundamnboy.github.io/horizon/
- 每日更新：GitHub Actions，台北時間上午 10:43 起。執行 `update.py`，寫入 `db/`、`data.js` 與 `data/index.json`（給每日門面讀）。
- 抓不到的來源沿用舊值，頁尾會列出名稱。過期太久時，工作流程會以失敗結束，GitHub 會寄信。
- 衛星船隻偵測要在 Settings → Secrets → Actions 設定 `GFW_TOKEN`。沒有設定時沿用舊資料。
- 手動更新：`db/trends.csv`（Google 搜尋趨勢下載檔），以及 `index.html` 裡標有日期的研判。

## 資料授權

- 共機與船艦：pla-tracker（整理自國防部），CC BY 4.0
- 衛星船隻偵測：Powered by Global Fishing Watch，CC BY-NC 4.0，限非商業用途。這裡只存每日加總與 0.1 度網格，沒有單船資料。
- AI-GPR：Iacoviello 與 Tong，CC BY 4.0
- 其他來源列在網站頁尾，權利屬原單位。
