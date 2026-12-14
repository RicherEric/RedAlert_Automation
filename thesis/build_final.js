// 期末報告：資料驅動的多目標演化搜尋（NSGA-II），自動打贏紅色警戒 2 困難 AI。
// 版型、主題色沿用期中（build_midterm.js）；圖表都是 PowerPoint 原生圖表，數字直接讀結果檔：
//   results/soviet_vs_hard_robust_20261213_131002.json   NSGA-II 搜尋 v22（參數、每代紀錄、前緣）
//   results/v22_compare_20261213.json                    訓練／驗證對局的比較
//   logs/series_v23_20261214.tsv                          實機 10 場
// cd thesis && node build_final.js 最佳化方法_期末報告_M1527488.pptx
const pptxgen = require("pptxgenjs");
const fs = require("fs");
const os = require("os");
const path = require("path");

const findApplyTheme = () => {
  if (process.env.APPLY_THEME) return process.env.APPLY_THEME;
  const stack = [path.join(os.homedir(), ".claude", "skills")];
  while (stack.length) {
    const dir = stack.pop();
    let entries = [];
    try { entries = fs.readdirSync(dir, { withFileTypes: true }); } catch { continue; }
    for (const e of entries) {
      const p = path.join(dir, e.name);
      if (e.isDirectory()) stack.push(p);
      else if (e.name === "apply_theme.js" && p.includes(path.join("pptx", "scripts"))) return p;
    }
  }
  throw new Error("找不到 pptx skill 的 apply_theme.js；請設環境變數 APPLY_THEME 指到它");
};
const { applyTheme } = require(findApplyTheme());

const OUT = process.argv[2] || "final.pptx";
const ROOT = path.resolve(__dirname, "..");
const IMG = (n) => path.join(ROOT, "thesis/images", n);
const V = path.join(ROOT, "thesis/videos") + "/";
const readJson = (p) => JSON.parse(fs.readFileSync(path.join(ROOT, p), "utf8"));

// ---------------------------------------------------------------- data
const RUN = readJson("results/soviet_vs_hard_robust_20261213_131002.json");
const CMP = readJson("results/v22_compare_20261213.json").results;
const GENS = RUN.generations;
const SET = RUN.settings;
const FRONT = RUN.front;
const PICK = FRONT[RUN.chosen];
const cmp = (plan, split) => CMP.find((r) => r.plan === plan && r.split === split);
const BASE_TRAIN = cmp("live_APOC10", "train");
const LIVE = fs.readFileSync(path.join(ROOT, "logs/series_v23_20261214.tsv"), "utf8").trim().split(/\r?\n/).slice(1)
  .map((l) => l.split("\t")).map((c) => ({ game: +c[0], result: c[2], victory: +c[3], depart: +c[5], spent: +c[6] }));
const LIVE_WINS = LIVE.filter((g) => g.result === "贏");
const avg = (xs) => xs.reduce((a, b) => a + b, 0) / xs.length;
const fmt = (n) => Math.round(n).toLocaleString("en-US");
const pct = (x) => `${Math.round(x * 100)}%`;
const FPS = 20.8; // speed setting 3
const mins = (frames) => (frames / FPS / 60).toFixed(1);

const THEME = {
  name: "Final",
  headFontFace: "Microsoft JhengHei",
  bodyFontFace: "Microsoft JhengHei",
  colors: {
    dk1: "1F2937", lt1: "FFFFFF", dk2: "4B5563", lt2: "F3F4F6",
    accent1: "1D4ED8", accent2: "B91C1C", accent3: "9CA3AF", accent4: "D97706",
    accent5: "047857", accent6: "6B7280", hlink: "1D4ED8", folHlink: "6B7280",
  },
};
const HEX = THEME.colors;

const pres = new pptxgen();
pres.layout = "LAYOUT_16x9"; // 10 x 5.625 in
pres.theme = { headFontFace: THEME.headFontFace, bodyFontFace: THEME.bodyFontFace };
pres.title = "期末報告：用演化演算法自動打贏紅色警戒 2 困難 AI";
const C = pres.SchemeColor;

pres.defineSlideMaster({
  title: "TITLE",
  background: { color: HEX.lt1 },
  objects: [
    { placeholder: { options: { name: "title", type: "title", x: 0.7, y: 0.9, w: 5.8, h: 1.6, fontSize: 28, bold: true, color: C.text1, valign: "bottom", align: "left", margin: 0 }, text: "" } },
    { placeholder: { options: { name: "body", type: "body", x: 0.7, y: 2.75, w: 5.6, h: 2.0, fontSize: 13, color: C.text2, valign: "top", align: "left", margin: 0 }, text: "" } },
  ],
});
pres.defineSlideMaster({
  title: "CONTENT",
  background: { color: HEX.lt1 },
  margin: [0.5, 0.5, 0.5, 0.5],
  objects: [
    { placeholder: { options: { name: "title", type: "title", x: 0.6, y: 0.3, w: 8.8, h: 0.7, fontSize: 24, bold: true, color: C.text1, valign: "middle", align: "left", margin: 0 }, text: "" } },
    { line: { x: 0.6, y: 1.05, w: 8.8, h: 0, line: { color: C.accent1, width: 1.5 } } },
  ],
  slideNumber: { x: 9.0, y: 5.2, w: 0.5, h: 0.25, fontSize: 9, color: C.accent3, align: "right" },
});

const slide = (section, title) => {
  const s = pres.addSlide({ masterName: "CONTENT", sectionTitle: section });
  s.addText(title, { placeholder: "title" });
  return s;
};
const text = (s, t, o) => s.addText(t, { isTextBox: true, margin: 0, color: C.text1, fontSize: 15, valign: "top", ...o });
// 條列：字串是一般項目，[粗體, 說明] 是「標籤：說明」
const bullets = (s, items, o) => s.addText(items.flatMap((it, i) => {
  const last = i === items.length - 1;
  const opts = { bullet: true, paraSpaceAfter: 8 };
  if (typeof it === "string") return [{ text: it, options: { ...opts, breakLine: !last } }];
  return [{ text: it[0], options: { ...opts, bold: true } }, { text: it[1], options: { breakLine: !last } }];
}), { isTextBox: true, margin: 0, color: C.text1, fontSize: 14, valign: "top", ...o });
const source = (s, t) => text(s, t, { x: 0.6, y: 5.2, w: 8.2, h: 0.25, fontSize: 9, color: C.accent3 });
const box = (s, t, x, y, w, h, o = {}) => s.addText(t, {
  shape: pres.shapes.ROUNDED_RECTANGLE, rectRadius: 0.08, x, y, w, h, margin: 0.06,
  fill: { color: C.background1 }, line: { color: C.accent1, width: 1.25 },
  fontSize: 11.5, color: C.text1, align: "center", valign: "middle", ...o,
});
const arrow = (s, x, y, w, h, o = {}) => s.addShape(pres.shapes.LINE, {
  x, y, w, h, line: { color: C.text2, width: 1.5, endArrowType: "triangle" }, ...o,
});
const two = (head, sub, subColor = C.text2) => [
  { text: head, options: { bold: true, breakLine: true } }, { text: sub, options: { fontSize: 9.5, color: subColor } }];
// 大數字＋小標
const stat = (s, x, y, w, big, label, color = C.accent1) => {
  text(s, big, { x, y, w, h: 0.62, fontSize: 30, bold: true, color });
  text(s, label, { x, y: y + 0.64, w, h: 0.5, fontSize: 11, color: C.text2 });
};
// 頁面右上角的小標籤：對應到架構圖哪一格
const mapTag = (s, t) => s.addText(t, {
  shape: pres.shapes.ROUNDED_RECTANGLE, rectRadius: 0.06, x: 7.75, y: 0.45, w: 1.65, h: 0.36, margin: 0.03,
  fill: { color: C.background2 }, line: { color: C.accent1, width: 1 }, fontSize: 10, color: C.accent1, bold: true,
  align: "center", valign: "middle", objectName: "map tag",
});
// 圖表共同樣式：字、格線、標籤每張都一樣
const AXIS = { catAxisLabelColor: HEX.dk2, valAxisLabelColor: HEX.dk2, catAxisLabelFontSize: 10, valAxisLabelFontSize: 10,
  catAxisLabelFontFace: "+mn-lt", valAxisLabelFontFace: "+mn-lt", valGridLine: { color: "E5E7EB", size: 0.75 },
  catGridLine: { style: "none" }, catAxisLineShow: true, valAxisLineShow: false,
  titleFontFace: "+mn-lt", titleFontSize: 12, titleColor: HEX.dk1, showTitle: true,
  dataLabelFontFace: "+mn-lt", dataLabelFontSize: 10, dataLabelColor: HEX.dk1,
  legendFontFace: "+mn-lt", legendFontSize: 10, legendColor: HEX.dk2,
  catAxisTitleFontFace: "+mn-lt", valAxisTitleFontFace: "+mn-lt", catAxisTitleFontSize: 10, valAxisTitleFontSize: 10,
  catAxisTitleColor: HEX.dk2, valAxisTitleColor: HEX.dk2 };

// ================================================================ 1. title (~10 s)
pres.addSection({ title: "問題" });
{
  const s = pres.addSlide({ masterName: "TITLE", sectionTitle: "問題" });
  s.addText("用演化演算法自動打贏紅色警戒 2 困難 AI", { placeholder: "title" });
  s.addText([
    { text: "期末報告", options: { breakLine: true, bold: true } },
    { text: "報告人：M1527488 柯義詮", options: { breakLine: true } },
    { text: " ", options: { breakLine: true, fontSize: 8 } },
    { text: "實機資料校正模擬器 → NSGA-II 多目標搜尋 → 實機驗證" },
  ], { placeholder: "body" });
  s.addImage({ path: IMG("Cncyr-cover.jpg"), x: 7.07, y: 1.3, w: 2.0, h: 2.52, altText: "紅色警戒 2：尤里的復仇 遊戲封面", objectName: "yr cover" });
  text(s, "紅色警戒 2：尤里的復仇", { x: 6.6, y: 3.9, w: 2.93, h: 0.3, fontSize: 10, color: C.accent3, align: "center" });
  text(s, "封面圖片來源：Wikipedia（合理使用）", { x: 6.6, y: 5.2, w: 2.93, h: 0.25, fontSize: 8, color: C.accent3, align: "center" });
  s.addNotes("（約 10 秒）大家好，我的期末報告是用演化演算法，讓程式自己打贏紅色警戒 2 裡最難的困難 AI。做法分三步：用實機資料校正模擬器、用 NSGA-II 搜尋方案、再拿到實機驗證。");
}

// ================================================================ 2. the problem (~25 s)
{
  const s = slide("問題", "要解的問題：一個方案 = 26 個整數");
  const units = [["APOC", "天啟坦克"], ["HTK", "防空履帶車"], ["HTNK", "犀牛坦克"], ["E2", "動員兵"], ["SHK", "磁爆步兵"], ["BORIS", "菁英戰鬥兵"]];
  units.forEach(([id, name], i) => {
    const x = 0.6 + (i % 3) * 1.6, y = 1.3 + Math.floor(i / 3) * 1.15;
    s.addImage({ path: IMG(`units/${id}.png`), x, y, w: 0.85, h: 0.68, altText: `${name}的遊戲圖示`, objectName: `cameo ${id}` });
    text(s, name, { x, y: y + 0.72, w: 1.5, h: 0.3, fontSize: 10, color: C.text2 });
  });
  bullets(s, [
    ["部隊：", `${SET.candidates.length} 種兵各蓋幾個`],
    ["先蓋：", `開局 ${SET.early.length} 種東西各蓋幾個（採礦車、工程師、工業工廠…）`],
    ["限制：", `最多 ${SET.max_units} 個單位、要蓋得完`],
  ], { x: 0.6, y: 3.7, w: 4.9, h: 1.4, fontSize: 12.5 });
  text(s, "目標：打贏困難 AI，而且越快越好", { x: 5.6, y: 1.3, w: 3.8, h: 0.4, fontSize: 15, bold: true, color: C.accent1 });
  bullets(s, [
    ["兩個目標互相衝突：", "早出發快但容易輸，晚出發穩但慢"],
    ["評估很貴：", "實機一場約 25 分鐘，不可能拿實機試幾千個方案"],
    ["所以：", "先做一個跟實機對得上的模擬器，再讓演算法在模擬器裡找"],
  ], { x: 5.6, y: 1.85, w: 3.8, h: 3.2, fontSize: 12.5 });
  source(s, "圖示：遊戲內單位圖示（合理使用）；建造的先後順序交給事先訓練好的建造模型，不放進搜尋");
  s.addNotes("（約 25 秒）我要找的是一個方案：13 種兵各蓋幾個，加上開局先蓋哪些東西，一共 26 個整數。目標是打贏困難 AI，而且越快越好，但這兩件事互相衝突：早出發快但容易輸，晚出發穩但慢。另外實機一場要 25 分鐘，不可能拿實機去試幾千個方案，所以要先做一個跟實機對得上的模擬器。");
}

// ================================================================ 3. architecture (~30 s)
{
  const s = slide("問題", "整體架構：資料先準備好，演算法再找答案");
  s.addShape(pres.shapes.RECTANGLE, { x: 0.45, y: 1.2, w: 4.6, h: 3.55, fill: { color: C.background2 }, line: { type: "none" }, objectName: "prep lane" });
  text(s, "資料：搜尋之前就先準備好", { x: 0.55, y: 1.25, w: 4.4, h: 0.3, fontSize: 11, bold: true, color: C.text2 });
  box(s, two("117 場實機紀錄", "每秒一筆，全場單位位置、血量"), 0.6, 1.65, 1.75, 0.85, { objectName: "data box" });
  box(s, two("校正模擬器", "經濟、戰鬥、AI 移動"), 2.95, 1.65, 1.95, 0.85, { objectName: "sim box" });
  box(s, two("76 場 AI 時間軸", "每一刻 AI 有什麼，當對手"), 2.95, 2.7, 1.95, 0.85, { objectName: "opponent box" });
  box(s, two("好起點：15 個", "1,299 個已知方案先評分"), 2.95, 3.75, 1.95, 0.85, { objectName: "topk box" });
  arrow(s, 2.35, 2.07, 0.6, 0, { objectName: "data to sim" });
  arrow(s, 2.35, 2.2, 0.6, 0.92, { objectName: "data to opponents" });
  text(s, "另 38 場留著不用 → 驗證", { x: 0.6, y: 2.75, w: 1.75, h: 0.8, fontSize: 10, color: C.accent4, bold: true });
  text(s, "NSGA-II：每一代跑一次", { x: 5.4, y: 1.25, w: 3.5, h: 0.3, fontSize: 11, bold: true, color: C.text2 });
  const steps = [["族群 60 個方案", null], ["模擬評分：和 76 場 AI 逐場打", "4 個目標"], ["非支配排序＋擁擠距離", null], ["競賽選擇、交配、突變", null]];
  let y = 1.6;
  const mids = steps.map(([head, sub], i) => {
    const h = sub ? 0.62 : 0.46;
    box(s, sub ? two(head, sub, C.accent1) : head, 5.4, y, 3.3, h, { objectName: `step ${i + 1}` });
    if (i < steps.length - 1) arrow(s, 7.05, y + h, 0, 0.18, { objectName: `step arrow ${i + 1}` });
    const mid = y + h / 2;
    y += h + 0.18;
    return mid;
  });
  const [top, bottom] = [mids[0], mids[mids.length - 1]];
  s.addShape(pres.shapes.LINE, { x: 8.7, y: bottom, w: 0.25, h: 0, line: { color: C.text2, width: 1.5 }, objectName: "loop 1" });
  s.addShape(pres.shapes.LINE, { x: 8.95, y: top, w: 0, h: bottom - top, line: { color: C.text2, width: 1.5 }, objectName: "loop 2" });
  arrow(s, 8.7, top, 0.25, 0, { flipH: true, objectName: "loop 3" });
  text(s, "40 代", { x: 9.0, y: (top + bottom) / 2 - 0.15, w: 0.45, h: 0.3, fontSize: 9, color: C.text2 });
  // the simulator and the AI timelines feed the scoring step, the good starts the population;
  // a negative h corrupts the file, so arrows that go up start at the top and flip
  arrow(s, 4.9, 2.07, 0.5, 0.42, { objectName: "sim to scoring" });
  arrow(s, 4.9, 2.62, 0.5, 0.5, { flipV: true, objectName: "opponents to scoring" });
  arrow(s, 4.9, 1.83, 0.5, 2.34, { flipV: true, objectName: "topk to population" });
  box(s, "挑「平均每贏一場最快」→ 沒看過的對局 → 實機", 5.4, y + 0.05, 3.3, 0.42, { fontSize: 10.5, bold: true, color: C.accent1, fill: { color: C.background2 }, objectName: "output" });
  source(s, "實機紀錄：程式自己開遊戲、建造、進攻，只讀記憶體（不改遊戲）；只跟電腦 AI 打遭遇戰");
  s.addNotes("（約 30 秒）整體架構分兩半。左邊是搜尋前就準備好的：程式自己打了 117 場、每秒記錄全場單位，用來校正模擬器；其中 76 場困難 AI 每一刻有什麼兵、什麼建築，直接當對手；以前找過的方案先評分，取 15 個當好起點。另外 38 場刻意不用，留著驗證。右邊是 NSGA-II：60 個方案，每個都在模擬器裡和 76 場 AI 逐場打，排序、選擇、交配、突變，跑 40 代。");
}

// ================================================================ 4. simulator (~25 s)
pres.addSection({ title: "方法" });
{
  const s = slide("方法", "模擬器：先看誤差最大的幾段，補上缺的機制");
  s.addChart(pres.charts.BAR, [{ name: "我方損失 R²", labels: ["第一版", "＋風暴", "＋戰機彈藥", "＋駐軍等"], values: [0.09, 0.15, 0.27, 0.48] }], {
    x: 0.5, y: 1.25, w: 5.2, h: 3.8, barDir: "col", chartColors: [HEX.accent1], showValue: true, dataLabelPosition: "outEnd",
    dataLabelFormatCode: "0.00", valAxisMinVal: 0, valAxisMaxVal: 0.6, valAxisLabelFormatCode: "0.0", showLegend: false, catAxisLabelRotate: 0,
    title: "預測 30 秒內我方損失（沒參與校正的交戰）", ...AXIS, objectName: "calibration chart",
  });
  bullets(s, [
    "從真實局面模擬 30 秒，和實際損失比",
    "差最多的幾段：AI 的閃電風暴在打我方基地，模擬器根本沒有這個機制 → 補上",
  ], { x: 6.0, y: 1.3, w: 3.4, h: 1.7, fontSize: 12 });
  text(s, "AI 怎麼移動：從紀錄學", { x: 6.0, y: 3.05, w: 3.4, h: 0.35, fontSize: 13, bold: true, color: C.accent1 });
  text(s, [
    { text: "手寫規則 R² ", options: { color: C.text2 } }, { text: "−3.1", options: { bold: true, color: C.accent2 } },
    { text: " → LightGBM ", options: { color: C.text2 } }, { text: "0.80", options: { bold: true, color: C.accent1, breakLine: true } },
    { text: "AI 單位約 8 成時間站著不動，「衝向最近的敵人」反而比不動還差", options: { fontSize: 11, color: C.text2 } },
  ], { x: 6.0, y: 3.45, w: 3.5, h: 1.2, fontSize: 13 });
  source(s, "按整場切開驗證；R² = 1 − 誤差平方和／變異");
  s.addNotes("（約 25 秒）模擬器準不準決定一切。我從真實局面模擬 30 秒，和實際的損失比，第一版 R² 只有 0.09。我沒有直接調參數，而是去看誤差最大的幾段在發生什麼，發現是 AI 的閃電風暴，模擬器根本沒有這個機制；一輪一輪補上缺的機制，到 0.48。AI 怎麼移動也一樣，手寫規則比讓它站著不動還差，改用 LightGBM 從紀錄學，R² 0.80。");
}

// ================================================================ 5. NSGA-II setup (~30 s)
{
  const s = slide("方法", "NSGA-II：四個目標同時看，不先加權");
  const objs = [["勝率", "越高越好"], ["平均每贏一場的時間", "越短越好"], ["花費", "越少越好"], ["剩餘兵力", "越多越好"]];
  objs.forEach(([head, dir], i) => {
    const x = 0.6 + (i % 2) * 2.1, y = 1.3 + Math.floor(i / 2) * 0.8;
    box(s, [{ text: head, options: { bold: true, fontSize: 12, breakLine: true } }, { text: dir, options: { fontSize: 10, color: C.accent1 } }],
      x, y, 2.0, 0.68, { fill: { color: i === 1 ? C.background2 : C.background1 }, line: { color: C.accent1, width: i === 1 ? 2.25 : 1 }, objectName: `objective ${i + 1}` });
  });
  text(s, "每贏一場的時間 ＝（贏的幀數總和 ＋ 輸的場數 × 48,000）÷ 贏的場數", { x: 0.6, y: 2.95, w: 4.2, h: 0.55, fontSize: 11.5, bold: true });
  text(s, "快但常輸的方案，這個數字反而變大，所以它同時懲罰輸和慢。最後從前緣裡挑它最小的。", { x: 0.6, y: 3.55, w: 4.2, h: 0.8, fontSize: 11.5, color: C.text2 });
  const hdr = (t) => ({ text: t, options: { bold: true, color: HEX.lt1, fill: { color: HEX.accent1 } } });
  const rows = [
    [hdr("搜尋參數"), hdr("設定")],
    ["族群／代數", `${SET.pop_size} × ${SET.generations} 代`],
    ["選擇", "二元競賽（前緣層級、擁擠距離）"],
    ["交配", `均勻交配，交配率 ${SET.crossover_rate}`],
    ["突變", "±1、換成等值的兵、重設"],
    ["限制條件", "Deb 可行性規則（不用權重）"],
    ["初始族群", `${fmt(SET.known_plans)} 個已知方案取前 ${SET.top_k}`],
    ["評分", `每個方案 × ${RUN.games.length} 場 AI`],
    ["計算量", "12 核心，約 8.3 小時"],
  ].map((r, i) => i === 0 ? r : r.map((c, j) => ({ text: c, options: { bold: j === 0, color: j === 0 ? HEX.dk2 : HEX.dk1 } })));
  s.addTable(rows, { x: 5.1, y: 1.3, w: 4.3, colW: [1.25, 3.05], fontSize: 11, fontFace: "Microsoft JhengHei",
    border: { type: "solid", color: "E5E7EB", pt: 0.75 }, rowH: 0.38, valign: "middle", margin: 0.05, objectName: "parameters" });
  source(s, `48,000 幀 ≈ 38 分鐘（以前輸的場次大約拖到這裡）；參數：results/soviet_vs_hard_robust_20261213_131002.json`);
  s.addNotes("（約 30 秒）每個方案算四個目標：勝率、平均每贏一場的時間、花費、剩餘兵力。最重要的是第二個：輸一場算 48,000 幀，所以很快但常輸的方案，平均反而變慢，它同時懲罰輸和慢。四個目標不先加權，NSGA-II 先找出所有沒被全面比下去的方案，也就是前緣，最後才挑。參數在右邊：60 個方案跑 40 代，限制條件用 Deb 的可行性規則，初始族群放 15 個已知的好方案，12 核心跑了大約 8 小時。");
}

// ================================================================ 6. results: convergence + front (~30 s)
pres.addSection({ title: "結果" });
{
  const s = slide("結果", "搜尋結果：第 13 代找到，前緣攤開取捨");
  const labels = GENS.map((g) => String(g.generation));
  s.addChart(pres.charts.LINE, [{ name: "每贏一場（千幀）", labels, values: GENS.map((g) => +(g.best_frames_per_win / 1000).toFixed(1)) }], {
    x: 0.5, y: 1.2, w: 4.4, h: 3.4, chartColors: [HEX.accent1], lineSize: 2, lineDataSymbol: "none", showLegend: false,
    valAxisMinVal: 30, valAxisMaxVal: 48, valAxisLabelFormatCode: "0", catAxisLabelFrequency: 5, showCatAxisTitle: true, catAxisTitle: "代",
    title: "收斂：前緣中最快的方案（千幀）", ...AXIS, objectName: "convergence frames",
  });
  const pts = FRONT.map((p, i) => ({ x: Math.round(p.win_rate * 100), y: +(Math.min(p.mean_frame, 160000) / 1000).toFixed(1), pick: i === RUN.chosen }));
  const base = { x: Math.round(BASE_TRAIN.win_rate * 100), y: +(BASE_TRAIN.per_win / 1000).toFixed(1) };
  s.addChart(pres.charts.SCATTER, [
    { name: "X", values: [...pts.map((p) => p.x), base.x] },
    { name: "前緣", values: [...pts.map((p) => (p.pick ? null : p.y)), null] },
    { name: "選中", values: [...pts.map((p) => (p.pick ? p.y : null)), null] },
    { name: "原本手挑", values: [...pts.map(() => null), base.y] },
  ], {
    x: 5.0, y: 1.2, w: 4.5, h: 3.4, chartColors: [HEX.accent3, HEX.accent1, HEX.accent2], lineSize: 0,
    lineDataSymbol: "circle", lineDataSymbolSize: 7, showLegend: true, legendPos: "b",
    valAxisMinVal: 0, valAxisMaxVal: 160, catAxisMinVal: 0, catAxisMaxVal: 100,
    showValAxisTitle: true, valAxisTitle: "每贏一場（千幀）", showCatAxisTitle: true, catAxisTitle: "勝率（%）",
    title: `最後的前緣 ${FRONT.length} 個方案`, ...AXIS, objectName: "pareto front",
  });
  const g0 = GENS[0], gb = GENS.find((g) => Math.round(g.best_frames_per_win) === Math.round(PICK.mean_frame));
  text(s, `第 0 代 ${fmt(g0.best_frames_per_win)} 幀、勝率 ${pct(g0.its_win_rate)} → 第 ${gb.generation} 代 ${fmt(gb.best_frames_per_win)} 幀、${pct(gb.its_win_rate)}；` +
    `選中：天啟 ×${PICK.army.APOC}、防空履帶車 ×${PICK.army.HTK}、V3 ×${PICK.army.V3}…`, { x: 0.6, y: 4.7, w: 8.8, h: 0.45, fontSize: 11.5, bold: true });
  source(s, "results/soviet_vs_hard_robust_20261213_131002*.json/csv；右圖每贏一場超過 160 千幀的畫在上緣");
  s.addNotes(`（約 30 秒）左邊是收斂過程：前緣裡最快的方案，第 0 代平均每贏一場要 4 萬 6 千幀，第 ${gb.generation} 代降到 3 萬 5 千，勝率從 68% 爬到 88%。右邊是最後的前緣，越右下越好：藍點是選中的方案，往左上是比較便宜、但勝率比較低的方案，取捨整個攤開來。紅點是我原本手挑、實機在用的方案，選中的方案勝率更高也更快。選中的方案是天啟 12 台、防空履帶車 10 台、V3 7 台，開局先多蓋採礦車和工程師、再蓋工業工廠。`);
}

// ================================================================ 7. validation (~30 s)
{
  const s = slide("結果", `驗證：沒看過的對局，再到實機 ${LIVE_WINS.length} 戰 ${LIVE_WINS.length} 勝`);
  const plans = [["v22_pick", "搜尋出來的"], ["live_APOC10", "原本手挑的"]];
  s.addChart(pres.charts.BAR, [
    { name: `搜尋用的 ${cmp("v22_pick", "train").games} 場`, labels: plans.map((p) => p[1]), values: plans.map(([k]) => Math.round(cmp(k, "train").win_rate * 100)) },
    { name: `沒看過的 ${cmp("v22_pick", "held").games} 場`, labels: plans.map((p) => p[1]), values: plans.map(([k]) => Math.round(cmp(k, "held").win_rate * 100)) },
  ], {
    x: 0.5, y: 1.2, w: 4.6, h: 3.9, barDir: "col", barGrouping: "clustered", chartColors: [HEX.accent3, HEX.accent1],
    showValue: true, dataLabelPosition: "outEnd", dataLabelFormatCode: '0"%"', valAxisMinVal: 0, valAxisMaxVal: 100,
    valAxisLabelFormatCode: '0"%"', showLegend: true, legendPos: "b", title: "模擬勝率", ...AXIS, objectName: "validation chart",
  });
  const dep = avg(LIVE.map((g) => g.depart)), win = avg(LIVE_WINS.map((g) => g.victory));
  text(s, "實機（困難 AI，連續 10 場）", { x: 5.5, y: 1.3, w: 3.9, h: 0.35, fontSize: 14, bold: true, color: C.accent1 });
  stat(s, 5.5, 1.75, 1.8, `${LIVE_WINS.length}／${LIVE.length}`, "勝場，沒輸、沒逾時", C.accent5);
  stat(s, 7.5, 1.75, 1.9, `${mins(win)} 分`, `平均獲勝（第 ${fmt(win)} 幀）`, C.text1);
  stat(s, 5.5, 3.05, 1.8, fmt(dep), `平均出發幀\n模擬預測 ${fmt(PICK.ready)}`, C.text1);
  text(s, "模擬的勝率反而偏保守；進攻段比實機快約 3,000 幀，是已知的誤差", { x: 7.5, y: 3.05, w: 1.9, h: 1.1, fontSize: 11, color: C.text2 });
  source(s, "沒看過的對局 = v14 以後的 38 場，搜尋時完全沒用到；results/v22_compare_20261213.json、logs/series_v23_20261214.tsv");
  s.addNotes(`（約 30 秒）驗證分兩層。第一層，換成搜尋時完全沒看過的 38 場對局：搜尋出來的方案從 88% 掉到 74%，原本手挑的從 78% 掉到 50%，搜尋出來的換了對手也比較穩。第二層是實機：對困難 AI 連續打 10 場，10 場全贏，平均 ${mins(win)} 分鐘獲勝；出發時間跟模擬預測幾乎一樣，勝率反而比模擬預測的還好。最後放一段實機影片。`);
}

// ================================================================ 8. video (~90 s)
{
  const s = slide("結果", "實機影片：從開局建造到打贏困難 AI");
  const video = V + "dash_hard_v22_music.mp4", cover = V + "dash_hard_v22_music_cover.png";
  if (fs.existsSync(video)) {
    s.addMedia({ type: "video", path: video, cover: fs.existsSync(cover) ? "data:image/png;base64," + fs.readFileSync(cover).toString("base64") : undefined,
      x: 1.6, y: 1.2, w: 6.8, h: 3.825, objectName: "live video" });
  } else {
    text(s, "（影片 thesis/videos/dash_hard_v22_music.mp4 還沒產生）", { x: 1.4, y: 2.8, w: 7.2, h: 0.5, align: "center", color: C.accent3 });
  }
  source(s, "左上：實機畫面；右上：同一時刻的全圖俯視；下：兵力與 AI 剩餘建築。配樂：Frank Klepacki〈Grinder〉，紅色警戒 2 原聲帶");
  s.addNotes("（約 90 秒，影片有配樂、自己播，可以少講）左上是實機畫面，右上是同一時刻的俯視圖，紅色是我方、藍色是 AI，下面是兵力和 AI 還剩幾棟建築。前段是程式照模型決定的順序建造、佔油井、蓋工業工廠；部隊蓋好後一起出發，在 AI 基地外集合，到齊才進攻。看下面 AI 建築的數字一路往下掉，直到 AI 被擊敗。");
}

// ================================================================ 9. wrap-up (~15 s)
pres.addSection({ title: "總結" });
{
  const s = slide("總結", "總結");
  bullets(s, [
    ["資料先準備好：", "實機紀錄校正模擬器，看誤差最大的幾段補機制"],
    ["多目標搜尋：", "NSGA-II 攤開勝率、時間、花費的取捨，最後才挑"],
    ["驗證三層：", `搜尋用 ${pct(PICK.win_rate)} → 沒看過的 ${pct(cmp("v22_pick", "held").win_rate)} → 實機 ${LIVE_WINS.length}/${LIVE.length}`],
  ], { x: 0.6, y: 1.35, w: 5.2, h: 2.4, fontSize: 14 });
  text(s, "限制", { x: 6.2, y: 1.35, w: 3.2, h: 0.35, fontSize: 14, bold: true, color: C.accent2 });
  bullets(s, ["一張地圖、一種對手", "方案開打前就定死", "還沒和隨機搜尋比"], { x: 6.2, y: 1.8, w: 3.2, h: 1.8, fontSize: 12.5 });
  text(s, "謝謝大家", { x: 0.6, y: 4.2, w: 8.8, h: 0.6, fontSize: 24, bold: true, color: C.text1, align: "center" });
  s.addNotes("（約 15 秒）總結：先用實機資料把模擬器校正到跟實機對得上，再用 NSGA-II 在模擬器裡把勝率和時間的取捨攤開來挑，最後在搜尋用的對局、沒看過的對局和實機三層驗證，實機 10 戰 10 勝。限制是只有一張地圖、一種對手，方案開打前就定死。謝謝大家。");
}

pres.writeFile({ fileName: OUT }).then(() => applyTheme(OUT, THEME)).then(() => console.log("wrote " + OUT));
