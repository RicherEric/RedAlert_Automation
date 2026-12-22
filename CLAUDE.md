# RedAlert_Automation

紅色警戒 2：尤里的復仇（YR 1.001，Steam 版）的策略最佳化專案，加上碩士課程的期中報告。
**一律用繁體中文回覆。** Python 一律用 `.venv\Scripts\python.exe`。

## 目前重點：期中報告 PPT（`thesis/`）

5 分鐘報告：導讀 Wang et al., *A Data-driven Approach to Solve a Production Constrained Build-order
Optimization Problem*（CCC 2019, IEEE），最後用紅色警戒 2 賣關子。報告人：M1527488 柯義詮。
版面刻意簡單，像人做的；講稿是報告者自己的口吻。

| 檔案 | 用途 |
| --- | --- |
| `thesis/build_midterm.js` | 產生投影片的程式（pptxgenjs），**改投影片就改這個檔**，不要直接改 pptx |
| `thesis/最佳化方法_期中報告_M1527488.pptx` | 產出的投影片（15 頁，第 14 頁內嵌影片） |
| `thesis/期中報告講稿_5分鐘.md` | 講稿：整場主線、時間表、5 分鐘版刪減、逐頁講稿、可能被問的問題、名詞小抄 |
| `thesis/script_md.py` | 講稿 md 的生成規則：每頁粗體重點句 `KEY`、標題 `TITLES`、5 分鐘版 `FIVE_MIN` |
| `thesis/update_script.py` | 從 pptx 的備忘稿重建講稿 md 的「使用方式」和「逐頁講稿」兩段 |
| `thesis/images/`、`thesis/videos/` | 論文截圖（式子、表 1、表 3、圖 1、圖 2）、遊戲圖示、實機影片 |
| `thesis/NotebookLM_逐字稿.txt` | NotebookLM 對這篇論文的講解，可參考它的講法 |
| `thesis/build_final.js` → `thesis/最佳化方法_期末報告_M1527488.pptx` | 期末投影片（11 頁、約 6 分 50 秒，講稿在備忘稿）：數字讀 `results/soviet_vs_hard_robust_20261213_131002.json`、`results/v22_compare_20261213.json`、`logs/series_v23_20261214.tsv`；第 10 頁影片 `thesis/videos/dash_hard_v22_music_150.mp4`（`tools/make_side_by_side.py thesis/videos/raw_hard_v22_wide --fast-step 21 --step 7 --music thesis/videos/grinder.wav --color-names "紅（蘇聯）,藍（美國）"` 產生；配樂和內嵌它的 pptx 有著作權，不進 git） |
| `thesis/期末報告講稿_5分鐘.md` | 期末講稿：主線、數字一覽、時間表、逐頁講稿、可能被問的問題、名詞小抄；原文在 `build_final.js` 的 `addNotes`，改了要同步；線上版（Claude Docs）https://claude.ai/artifact/UwJD2CNrEmkNZoargLXbVG 也要同步 |

論文 PDF 因授權不在 git 裡（學校從 IEEE Xplore 下載），要自己放到 `thesis/`。

### 改投影片的流程

```powershell
cd thesis; npm install                       # 第一次：裝 pptxgenjs 3.12.0
node build_midterm.js 最佳化方法_期中報告_M1527488.pptx       # 重建投影片（PowerPoint 要先關掉，不然檔案被鎖）
cd ..; .venv\Scripts\python.exe thesis\update_script.py   # 備忘稿改了就重建講稿 md
```

- `build_midterm.js` 需要 Claude Code pptx skill 的 `apply_theme.js` 來寫入主題色，會自動在 `~/.claude/skills` 底下找；
  找不到就設環境變數 `APPLY_THEME` 指到它。`apply_theme.js` 找不到 pptxgenjs 時，要設 `NODE_PATH` 指到 `thesis/node_modules`。
- 每頁的講稿寫在 `s.addNotes("（約 N 秒）……")`，秒數會被 `script_md.py` 拿去算時間表。
  改了講稿要確認 `KEY` 的粗體句還在講稿裡，不然 `update_script.py` 會報 `KEY MISSING`。
- 改完要檢查：跑 pptx skill 的 `validate.py`，再轉成 PDF/圖片看每頁有沒有文字重疊或超出。
- 線上版講稿（Claude Docs）：https://claude.ai/artifact/PsuduQXMuahs52V5zRft5E ，md 改了要同步。
- `期中報告_5分鐘(無影片).pptx`、`論文導讀_資料驅動建造順序.pptx`、`build_deck.js`、`講稿_完整版.html` 是舊版，不用維護。

### 報告的結構（15 頁）

1 標題 → 2 什麼是 Build-order → 3 到底要出多少兵（式 1–3）→ **4 整體架構圖：資料先算好，演算法再找答案**
→ 5 先改寫題目：懲罰函數（式 4–5）→ 6–7 地圖 ①：ξ 從錄影學、學出來的門檻（表 1）
→ 8 論文用改良版基因演算法 → 9 改良 ①：模擬退火 → 10 改良 ②：高手開局 TopK＋實驗設定
→ 11 結果（圖 1、圖 2）→ 12 表 3（長度 200 的七列）→ 13 紅警單位 → 14 影片：自動打贏簡單 AI → 15 總結與期末預告。
順序照論文章節：第 3 節定題目（3.2 懲罰函數 → 3.3 學 ξ），第 4 節找答案（基因演算法＋模擬退火、TopK）。
第 5–12 頁右上角有「地圖：…」標籤對應到架構圖；第 4、8–10 頁底下有同一排「論文的兩個改良」小框（`fixRow`），
第 9–10 頁講到哪一個就亮哪一格。紅警部分只秀成果，訓練方法留到期末。
**一律照論文的角度解釋**：論文有寫的理由照原文講，論文沒寫的就說「論文沒寫」，不要用我們自己的推理當成理由。
投影片和講稿**不講「第幾節」**（台下沒看過論文），只講式、圖、表的編號；章節只留在講稿表格的「原文位置」欄給自己查。
投影片上不要寫參考文獻編號（例如 [6]、[20]），台下看不到參考文獻；改寫「論文第 2 節的前人研究」或作者名。

### 已經跟使用者確認過的論文理解（講錯會被問倒）

- ξ 是**對手**的兵量門檻（及格線），不是答案；兵量向量依總兵量**由少到多**排，取第 N·p 名（p = 0.5 = 正中間）。論文沒說 N 是多少（每場有兩個玩家），不要講「第 230 名」。
  p 越大取越後面、兵越多，所以越保守；論文只做了 p = 0.5。表 1 的數字是「看到的對手這種兵有幾隻」，不是分數。式 (6) 是 ≤，講「不少於」不講「贏過」。
- 演算法要找的是建造順序（最長 200 步，一步 = 蓋一個東西）；ξ 算一次就固定，用在基因演算法每一代的評分。
- 式 3 的理由（第 3.1 節）：只求總兵數最多不合理，因為有些兵比較貴、比較難生產，所以每種兵每個時段加最低數量。
- 懲罰函數的理由照**論文第 3.2 節**講：式 3 要先指定 ξ 的數值，讓題目難以精確定義，
  所以「先用懲罰函數改寫目標，再從資料學 ξ」。它屬於定題目，不是基因演算法的改良。
- 式 5 每格分數 = 台數 + δ：達標是 2×台數 − ξ，沒達標再減 N。N 論文只說「用來懲罰兵量不足」、設成「解的複雜度」，
  沒給數字也沒說很大，不要講「大 N 保證不合格的一定輸」。
- 資料用在兩個地方：ξ 屬於第 3 節（定題目），TopK 屬於第 4 節（幫演算法）；架構圖左半不要叫「資料定題目」。
- 表 1 的兵種用途：論文只介紹攻城坦克（火力強、裝甲厚、打不到空中）；「坦克大戰」這類解讀論文沒寫。
- 圖 1、圖 2 本身就有用懲罰函數，負分是扣出來的；過門檻的格子 2×台數 − ξ ≥ 0，所以負分 = 有格子沒過（不能說「很多格」）。高手開局第 0 代也是負的（−100～−300），論文沒解釋；
  我們的推論：真實比賽不會 6 種兵每格都備齊，而且論文抽建造順序時跳過表 1 以外的項目、模擬器有簡化（這兩點論文有寫）。
- 第 4 節是「改良版基因演算法」：兩個改良，理由論文都有寫。
  ① 模擬退火：限制讓解區域「discrete and the connectivity poor」，單純 GA 在有限代數內很難找到滿意的解；模擬退火用來加強局部搜尋。
  ② TopK：好的初始族群很重要，能提升解的品質。
  為什麼選基因演算法論文**沒寫**；只能說第 2.1 節的前人研究（Macret 用基因演算法、[7]–[9] 用多目標演化演算法）大多用演化演算法。
  模擬器的理由（第 4 節）：每一代要評估很多條，直接跑遊戲太花時間，所以自製簡化模擬器。
- 模擬退火具體怎麼接進基因演算法論文沒寫，只引用文獻 [20]；論文寫實際跑 153 代；「剛好是溫度 1000 每代 ×0.9 降到 0.0001 的代數」是我們推算的。
- 「專家給 ξ」是主觀猜數字；高手開局是錄影裡實際打過、先評分再挑的建造順序，不矛盾。
- 實驗只證明 TopK 讓結果更好更穩（長度 200：36 → 240～253，標準差 ±182 → ±17～47）；
  論文結論說比依賴專家的做法好，但實驗兩邊的 ξ 一樣、只比起點；模擬退火有沒有用、真實遊戲有沒有用，論文都沒實驗。
- 時間：第 5.2 節文字說用錄影會增加時間，但表 3 長度 200 的時間是 193.69 → 180～184 秒；照表上的數字講。
- 每 12 幀記一次 ≈ 0.5 秒（母巢之戰 Fastest 約 24 fps，論文沒寫秒數）。

## 安全規則（實機相關，一定要遵守）

- 只能跟電腦 AI 打遭遇戰，或經朋友同意的區網對戰。**絕對不能上線上對戰／CnCNet。**
- 記憶體讀取（`monitor.py`、`ra2tools/memory.py`）只讀不寫。`ra2bridge.dll` 只聽 `127.0.0.1:47800`，網路對戰模式下拒絕執行。
- 改動前備份 `RA2MD.INI`，結束要還原（`autostart.py stop` 會做）。
- **每一次實機測試前都要先問使用者**，上一次的同意不算數。
- 只結束指定的 PID，不要用名稱整批砍程序。不要把遊戲視窗最小化（失去焦點會暫停）；啟動時約 15 秒內使用者不能動滑鼠鍵盤。
- 實機進行中不要跑吃 CPU 的工作。下載外部程式碼、建置或執行都要先取得使用者同意。

## 環境與換電腦要重建的東西

- 遊戲路徑預設 `D:\SteamLibrary\steamapps\common\Command & Conquer Red Alert II`（`ra2tools/launcher.py` 的 `DEFAULT_GAME_DIR`）。
- `python -m venv .venv` → `.venv\Scripts\pip install -r requirements.txt`。
- 不在 git 裡、要在新電腦重建的：
  - `data/*.ini`、`data/ra2md.csf`：遊戲著作權資料，跑 `extract.py "<遊戲路徑>"` 從 MIX 解出來。
  - `tools/third_party/`（Syringe、YRpp、yrpp-spawner）：`tools/build_spawner.bat`。
  - `tools/ra2bridge/out/`：`tools/ra2bridge/build.bat`（VS 2022，32 位元）。
  - `logs/`、`datasets/`、舊版模型：本機產物，沒有就算了。現行模型 `models/build` 有放在 git 裡。

## 研究進度（2026-11-07）

- 詳細用法與模型範圍見 `README.md`。核心：`ra2tools/`（經濟／戰鬥模擬、NSGA-II、記憶體讀取、bridge、
  `steward.py` 基地管理、`adapt.py` 依敵軍補兵）、`ra2opt.py`（最佳化）、`execute.py`（實機執行）、
  `opponent.py`（AI 時間軸、分位數對手）、`tools/robust_search.py`（對真實對局搜尋）、`tools/live_series.py`（連打）。
- 簡單 AI：實機約 5.4 分鐘自動打贏，和模擬預測差約 6%。
- 困難 AI：**2026-11-07 第一次實機獲勝**，series_v6 共 12 場 5 勝 4 敗 3 逾時、series_v7 6 場 3 勝 3 逾時，合計 18 場 8 勝（README「困難 AI」一節）。
  關鍵是早到（約第 16000 幀集結，AI 只有 1 座光稜塔）、部隊不脫節、模擬器校正 AI 主場加成（`b_damage = 1.5`）
  和戰鬥中補兵（每幀 3.0）。校正前模擬太樂觀（預測 71–83%、實機全輸），校正後預測 31–38%。
- 輸贏不是看抵達時 AI 的塔數或兵數（12 場對不起來），模擬單場戰鬥也分不出輸贏；
  輸的場次多半是正面交戰後全滅、只拆掉幾棟。下一步看戰鬥中的操作和兵種（反步兵太少）。
- 2026-11-09：series_v10（晚到，第 22.5k 幀集結）5 場全沒贏；修了模擬器四個結構錯誤（重複扣兵、對手延伸、行軍時間、出發後的反攻），
  搜尋加 `deadline_frames = 17500`，進攻先拆超級武器、建築分散、重組時多蓋戰車工廠（README「2026-11-09」一節）。
- 任何實機都要先問使用者。
