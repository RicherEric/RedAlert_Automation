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

// ================================================================ 1. title
pres.addSection({ title: "開場" });
{
  const s = pres.addSlide({ masterName: "TITLE", sectionTitle: "開場" });
  s.addText("用演化演算法自動打贏紅色警戒 2 困難 AI", { placeholder: "title" });
  s.addText([
    { text: "期末報告", options: { breakLine: true, bold: true } },
    { text: "報告人：M1527488 柯義詮", options: { breakLine: true } },
    { text: " ", options: { breakLine: true, fontSize: 8 } },
    { text: "延續期中導讀的論文：資料先算好，演算法再找答案", options: { breakLine: true } },
    { text: "方法：實機資料校正模擬器 → NSGA-II 多目標搜尋 → 實機驗證" },
  ], { placeholder: "body" });
  s.addImage({ path: IMG("Cncyr-cover.jpg"), x: 7.07, y: 1.3, w: 2.0, h: 2.52, altText: "紅色警戒 2：尤里的復仇 遊戲封面", objectName: "yr cover" });
  text(s, "紅色警戒 2：尤里的復仇", { x: 6.6, y: 3.9, w: 2.93, h: 0.3, fontSize: 10, color: C.accent3, align: "center" });
  text(s, "封面圖片來源：Wikipedia（合理使用）", { x: 6.6, y: 5.2, w: 2.93, h: 0.25, fontSize: 8, color: C.accent3, align: "center" });
  s.addNotes("（約 15 秒）大家好，期中我導讀了一篇用資料幫基因演算法排星海爭霸建造順序的論文，最後賣了個關子。期末就是把那套想法搬到紅色警戒 2：用實機資料校正模擬器，用多目標的演化演算法 NSGA-II 找方案，最後拿去打遊戲裡最難的困難 AI。");
}

// ================================================================ 2. goal and what the midterm promised
pres.addSection({ title: "問題" });
{
  const s = slide("問題", "期末要回答的三件事");
  const rows = [
    ["① 怎麼把論文的 ξ 和 TopK 搬到紅警", "ξ → 直接拿 76 場真實 AI 的時間軸當對手；TopK → 以前找過的方案先評分，取前 15 個當起點"],
    ["② 勝率和速度兩個目標怎麼兼顧", "不加權成一個分數，用 NSGA-II 同時看 4 個目標，最後挑「平均每贏一場最快」的"],
    ["③ 打不打得贏最難的困難 AI", "沒看過的 38 場對局模擬勝率 74%（手挑方案 50%）；實機 10 戰 10 勝"],
  ];
  rows.forEach(([q, a], i) => {
    const y = 1.35 + i * 1.18;
    box(s, q, 0.6, y, 3.4, 0.95, { fontSize: 13, bold: true, fill: { color: C.background2 }, align: "left", margin: 0.12, objectName: `question ${i + 1}` });
    arrow(s, 4.05, y + 0.47, 0.45, 0, { objectName: `answer arrow ${i + 1}` });
    text(s, a, { x: 4.6, y: y + 0.08, w: 4.8, h: 0.85, fontSize: 13, valign: "middle", objectName: `answer ${i + 1}` });
  });
  source(s, "期中最後一頁的「期末預告」；困難 AI = 遊戲內最難的電腦對手（Hard）");
  s.addNotes("（約 40 秒）期中最後一頁我預告了三件事。第一，論文的兩個關鍵 ξ 和 TopK 怎麼搬到紅警：我不學門檻，直接拿 76 場真實 AI 的發展紀錄當對手；TopK 就是以前找過的方案先評分、取前 15 個放進初始族群。第二，勝率和速度兩個目標怎麼兼顧：我用 NSGA-II 同時看四個目標，不先加權成一個分數。第三，能不能打贏最難的困難 AI：先講結論，在搜尋沒看過的對局上模擬勝率 74%，實機打了 10 場全贏。接下來一步一步講怎麼做到的。");
}

// ================================================================ 3. architecture
{
  const s = slide("問題", "整體架構：資料先算好，演算法再找答案");
  s.addShape(pres.shapes.RECTANGLE, { x: 0.45, y: 1.2, w: 4.6, h: 3.55, fill: { color: C.background2 }, line: { type: "none" }, objectName: "prep lane" });
  text(s, "資料：搜尋之前就先準備好", { x: 0.55, y: 1.25, w: 4.4, h: 0.3, fontSize: 11, bold: true, color: C.text2 });
  box(s, two("117 場實機紀錄", "每秒一筆，全場單位位置、血量"), 0.6, 1.65, 1.75, 0.85, { objectName: "data box" });
  box(s, two("校正模擬器", "經濟、戰鬥、AI 移動"), 2.95, 1.65, 1.95, 0.85, { objectName: "sim box" });
  box(s, two("76 場 AI 時間軸", "對手（對應論文的 ξ）"), 2.95, 2.7, 1.95, 0.85, { objectName: "opponent box" });
  box(s, two("TopK：15 個起點", "1,299 個已知方案先評分"), 2.95, 3.75, 1.95, 0.85, { objectName: "topk box" });
  arrow(s, 2.35, 2.07, 0.6, 0, { objectName: "data to sim" });
  arrow(s, 2.35, 2.2, 0.6, 0.92, { objectName: "data to opponents" });
  text(s, "v14 以後的 38 場留著不用 → 驗證", { x: 0.6, y: 2.75, w: 1.75, h: 0.8, fontSize: 10, color: C.accent4, bold: true });
  // right lane: one pass per generation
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
  // the simulator and the AI timelines feed the scoring step, TopK the population (ys: box middles on the right)
  arrow(s, 4.9, 2.07, 0.5, 0.42, { objectName: "sim to scoring" });
  arrow(s, 4.9, 2.62, 0.5, 0.5, { flipV: true, objectName: "opponents to scoring" });
  // up from TopK to the population box: a negative h corrupts the file, so start at the top and flip
  arrow(s, 4.9, 1.83, 0.5, 2.34, { flipV: true, objectName: "topk to population" });
  box(s, "挑「平均每贏一場最快」→ 沒看過的對局 → 實機", 5.4, y + 0.05, 3.3, 0.42, { fontSize: 10.5, bold: true, color: C.accent1, fill: { color: C.background2 }, objectName: "output" });
  source(s, "左半對應論文的「資料先算好」，右半是演化迴圈；實機打完的紀錄再送回左邊");
  s.addNotes("（約 45 秒）整體架構跟期中講的論文一樣分兩半。左邊是搜尋之前就準備好的：117 場我自己跑的實機紀錄，用來校正模擬器，包括經濟、戰鬥和 AI 怎麼移動；其中 76 場困難 AI 的發展時間軸直接當對手，這對應論文的 ξ；以前找過的 1,299 個方案先評分，取最好的 15 個當起點，對應 TopK。v14 以後的 38 場刻意不放進來，留著驗證。右邊是 NSGA-II 的迴圈：60 個方案，每個方案在模擬器裡和 76 場 AI 逐場打，算出四個目標，排序、選擇、交配、突變，跑 40 代。最後挑出來的方案，先在沒看過的對局上驗證，再上實機。");
}

// ================================================================ 4. paper vs ours
{
  const s = slide("問題", "論文的做法搬到紅警：哪些一樣、哪些不同");
  const hdr = (t) => ({ text: t, options: { bold: true, color: HEX.lt1, fill: { color: HEX.accent1 } } });
  const rows = [
    [hdr(""), hdr("論文（星海爭霸）"), hdr("我們（紅色警戒 2）")],
    ["要找什麼", "建造順序（最長 200 步）", "每種兵蓋幾個＋先蓋哪些（26 個整數）"],
    ["資料", "459 場職業選手錄影", "117 場自己的實機紀錄"],
    ["對手／ξ", "從錄影學兵量門檻 ξ", "直接用 76 場真實 AI 時間軸逐場打"],
    ["好起點", "高手開局評分取前 K 個", "1,299 個已知方案評分取前 15 個"],
    ["演算法", "基因演算法＋模擬退火，單一分數", "NSGA-II，4 個目標同時看"],
    ["限制條件", "懲罰函數（扣分）", "Deb 可行性規則（不用權重）"],
    ["驗證", "只在模擬器", "模擬 → 沒看過的對局 → 實機"],
  ].map((r, i) => i === 0 ? r : r.map((c, j) => ({ text: c, options: { bold: j === 0, color: j === 0 ? HEX.dk2 : HEX.dk1 } })));
  s.addTable(rows, { x: 0.6, y: 1.3, w: 8.8, colW: [1.4, 3.4, 4.0], fontSize: 12, fontFace: "Microsoft JhengHei",
    border: { type: "solid", color: "E5E7EB", pt: 0.75 }, rowH: 0.42, valign: "middle", margin: 0.06, objectName: "paper vs ours" });
  source(s, "論文：Wang et al., CCC 2019（期中導讀）");
  s.addNotes("（約 45 秒）這張表對照論文和我的做法。要找的東西不一樣：論文排 200 步的建造順序，我決定每種兵蓋幾個、開局先蓋哪些，一共 26 個整數，順序交給一個訓練好的建造模型。資料是我自己打的 117 場。論文從錄影學門檻 ξ，我沒有學門檻，因為我有真實 AI 每一秒蓋了什麼，乾脆讓方案直接跟 76 場 AI 逐場打。好起點一樣用 TopK。演算法我改成 NSGA-II，因為勝率和速度是兩個互相衝突的目標；限制條件不用懲罰函數，用 Deb 的可行性規則，不需要調權重。最大的不同是驗證：論文只在模擬器裡比，我還用沒看過的對局和實機驗證。");
}

// ================================================================ 5. the data
pres.addSection({ title: "資料與模擬器" });
{
  const s = slide("資料與模擬器", "資料：自己打出來的實機紀錄");
  mapTag(s, "架構：左半");
  stat(s, 0.6, 1.35, 2.0, "117", "實機紀錄檔\n（約 5.3 GB）");
  stat(s, 2.75, 1.35, 2.0, "19,662", "整理出的局面\n（每筆 112 個特徵）");
  stat(s, 4.9, 1.35, 2.0, "~1 秒", "一筆紀錄\n全場單位位置、血量");
  stat(s, 7.05, 1.35, 2.3, "76 ＋ 38", "困難 AI 對局\n搜尋用＋留著驗證", C.accent4);
  bullets(s, [
    ["怎麼收：", "程式自己開遊戲、建造、進攻；只讀記憶體（不改遊戲），每秒記一次雙方所有單位"],
    ["對手時間軸：", "每場記下 AI 每一刻有哪些兵和建築，搜尋時讓方案和它逐場打"],
    ["教訓：", "驗證一定要「按整場切開」：同一場相鄰的時刻很像，混在一起會高估準確度"],
  ], { x: 0.6, y: 2.75, w: 8.8, h: 2.2, fontSize: 13 });
  source(s, "logs/*.jsonl、datasets/states.csv.gz；只跟電腦 AI 打遭遇戰，不上線");
  s.addNotes("（約 40 秒）先講資料。論文用職業選手的錄影，我沒有，所以自己打：程式自己開遊戲、自己建造、自己進攻，同時只讀遊戲記憶體，每秒記一次雙方所有單位的位置和血量。累積了 117 個紀錄檔，大約 5.3 GB，整理成將近兩萬筆局面。其中困難 AI 的對局，v13 以前的 76 場給搜尋用，之後的 38 場留著驗證。這裡學到一個教訓：驗證一定要按整場切開，同一場相鄰的時刻幾乎一樣，混在一起準確度會被高估。");
}

// ================================================================ 6. calibrating the combat simulator
{
  const s = slide("資料與模擬器", "校正模擬器：先看誤差最大的幾段，補缺的機制");
  mapTag(s, "架構：校正模擬器");
  s.addChart(pres.charts.BAR, [{ name: "我方損失 R²", labels: ["第一版", "＋風暴", "＋戰機彈藥", "＋駐軍等"], values: [0.09, 0.15, 0.27, 0.48] }], {
    x: 0.5, y: 1.25, w: 5.2, h: 3.75, barDir: "col", chartColors: [HEX.accent1], showValue: true, dataLabelPosition: "outEnd",
    dataLabelFormatCode: "0.00", valAxisMinVal: 0, valAxisMaxVal: 0.6, valAxisLabelFormatCode: "0.0", showLegend: false, catAxisLabelRotate: 0,
    title: "預測 30 秒內我方損失（沒參與校正的 100 段交戰）", ...AXIS, objectName: "calibration chart",
  });
  text(s, "做法", { x: 6.0, y: 1.3, w: 3.4, h: 0.35, fontSize: 15, bold: true, color: C.accent1 });
  bullets(s, [
    "從真實局面出發模擬 30 秒，和實際的損失比",
    "挑差最多的幾段，看當時發生什麼",
    "例：AI 的閃電風暴打我方基地，附近沒有 AI 單位 → 模擬器根本沒有這個機制",
    "之後依序補上：入侵者戰機的彈藥、被佔領的民房（駐軍）、譚雅的 C4、超時空軍團兵",
    "每一輪都是「補機制」，不是調參數",
  ], { x: 6.0, y: 1.75, w: 3.4, h: 3.0, fontSize: 12 });
  source(s, "R² = 1 − 誤差平方和／變異；按整場切開，驗證段落不參與校正");
  s.addNotes("（約 45 秒）方案好不好全靠模擬器評分，所以模擬器要先跟實機對得上。做法是從紀錄裡某一刻的真實局面出發，模擬 30 秒，和實際雙方的損失比。第一版我方損失的 R² 只有 0.09，幾乎猜不到。我沒有直接調參數，而是挑誤差最大的幾段去看當時在發生什麼：結果是 AI 的閃電風暴在打我方基地，旁邊根本沒有 AI 單位，模擬器沒有這個機制。補上之後是 0.15；再補入侵者戰機一次只有一發彈藥、被佔領的民房、譚雅的 C4、超時空軍團兵，到 0.48。每一輪都是補機制，不是調參數。");
}

// ================================================================ 7. learning how the AI moves
{
  const s = slide("資料與模擬器", "AI 怎麼移動：不手寫規則，從紀錄學");
  mapTag(s, "架構：校正模擬器");
  s.addChart(pres.charts.BAR, [{ name: "R²", labels: ["不動", "照原本速度方向", "LightGBM（學出來的）"], values: [0, 0.48, 0.80] }], {
    x: 0.5, y: 1.25, w: 5.2, h: 3.75, barDir: "bar", chartColors: [HEX.accent1], showValue: true, dataLabelPosition: "outEnd",
    dataLabelFormatCode: "0.00", valAxisMinVal: 0, valAxisMaxVal: 1, valAxisLabelFormatCode: "0.0", showLegend: false,
    title: "預測每個 AI 單位 5 秒後的位移（按整場驗證）", ...AXIS, objectName: "ai move chart",
  });
  stat(s, 6.0, 1.35, 3.4, "−3.1", "手寫規則「直線衝向最近的我方單位」的 R²：比不動還差", C.accent2);
  bullets(s, [
    "AI 單位約 8 成時間站著不動，規則卻讓它們全部衝出去",
    ["輸入：", "自己的速度、到我方單位／建築／基地的距離、血量、兵種"],
    ["接進模擬器後：", "AI 損失 R² 0.51 → 0.58"],
  ], { x: 6.0, y: 2.65, w: 3.4, h: 2.4, fontSize: 12 });
  source(s, "LightGBM 梯度提升樹；評估時移動模型只用校正場次訓練，避免資料洩漏");
  s.addNotes("（約 35 秒）模擬器還有一塊是 AI 的部隊怎麼移動。我第一個直覺是寫規則：AI 直線衝向最近的我方單位。結果 R² 是負 3.1，比讓它們站著不動還差，因為困難 AI 的單位大約八成時間是站著的。所以改成從紀錄學：用 LightGBM 預測每個 AI 單位 5 秒後走到哪，輸入是速度、距離、血量、兵種，R² 到 0.80。接回模擬器之後，AI 損失的預測也跟著變準。");
}

// ================================================================ 8. decision variables
pres.addSection({ title: "NSGA-II 搜尋" });
{
  const s = slide("NSGA-II 搜尋", "決策變數：一個方案 = 26 個整數");
  mapTag(s, "架構：族群");
  const units = [["APOC", "天啟坦克"], ["HTK", "防空履帶車"], ["HTNK", "犀牛坦克"], ["E2", "動員兵"], ["SHK", "磁爆步兵"], ["BORIS", "菁英戰鬥兵"], ["ZEP", "基洛夫空艇"]];
  text(s, `部隊：13 種兵各蓋幾個（${SET.candidates.length} 個）`, { x: 0.6, y: 1.3, w: 5.0, h: 0.35, fontSize: 14, bold: true, color: C.accent1 });
  units.forEach(([id, name], i) => {
    const x = 0.6 + i * 0.72;
    s.addImage({ path: IMG(`units/${id}.png`), x, y: 1.75, w: 0.64, h: 0.51, altText: `${name}的遊戲圖示`, objectName: `cameo ${id}` });
    text(s, name, { x: x - 0.04, y: 2.3, w: 0.72, h: 0.4, fontSize: 8.5, color: C.text2, align: "center" });
  });
  text(s, "另有 V3 火箭車、防空步兵、警犬、恐怖機器人、瘋狂伊文、魔鬼終結者坦克", { x: 0.6, y: 2.75, w: 5.1, h: 0.3, fontSize: 10, color: C.text2 });
  text(s, `先蓋：開局 13 種東西各蓋幾個（${SET.early.length} 個，每種最多 ${SET.max_early} 個）`, { x: 0.6, y: 3.2, w: 5.1, h: 0.35, fontSize: 14, bold: true, color: C.accent1 });
  text(s, "採礦車、精煉廠、工程師、工業工廠、戰車工廠、防禦塔、坦克、步兵……", { x: 0.6, y: 3.6, w: 5.1, h: 0.3, fontSize: 12 });
  text(s, "限制條件", { x: 6.1, y: 1.3, w: 3.3, h: 0.35, fontSize: 14, bold: true, color: C.accent1 });
  bullets(s, [`部隊最多 ${SET.max_units} 個單位`, "基洛夫空艇最多 1 艘", "整支部隊要蓋得完"], { x: 6.1, y: 1.75, w: 3.3, h: 1.4, fontSize: 13 });
  text(s, "建造的先後順序不用搜尋", { x: 6.1, y: 3.2, w: 3.3, h: 0.35, fontSize: 14, bold: true, color: C.accent1 });
  text(s, "交給事先訓練好的建造模型（LightGBM）即時決定，實機用同一個", { x: 6.1, y: 3.6, w: 3.3, h: 0.8, fontSize: 12 });
  text(s, "例：天啟 ×12、防空履帶車 ×10、V3 ×7 … ｜ 先蓋 採礦車 ×2、工程師 ×2、工業工廠 ×1", { x: 0.6, y: 4.55, w: 8.8, h: 0.35, fontSize: 12, bold: true });
  source(s, "圖示：遊戲內單位圖示（合理使用）；排除要展開才能開火的單位（實機控制還不會）");
  s.addNotes("（約 40 秒）一個方案就是 26 個整數。前 13 個是部隊：每種兵蓋幾個，例如天啟坦克、防空履帶車、犀牛坦克、動員兵、磁爆步兵等。後 13 個是開局先蓋的東西：採礦車、工程師、工業工廠這些，每種最多 8 個。限制條件有三個：部隊最多 40 個單位、基洛夫空艇最多一艘、整支部隊要蓋得完。至於先蓋什麼、後蓋什麼的順序，不放進搜尋，交給一個事先訓練好的建造模型即時決定，實機也是用同一個模型，所以模擬和實機的順序對得上。");
}

// ================================================================ 9. objectives
{
  const s = slide("NSGA-II 搜尋", "四個目標同時看，不先加權成一個分數");
  mapTag(s, "架構：模擬評分");
  const objs = [
    ["勝率", "和 76 場 AI 逐場打，贏幾場", "越高越好"],
    ["平均每贏一場的時間", "（贏的幀數總和 ＋ 輸的場數 × 48,000）÷ 贏的場數", "越短越好"],
    ["花費", "整個方案要花多少錢", "越少越好"],
    ["剩餘兵力", "打贏時部隊還剩多少", "越多越好"],
  ];
  objs.forEach(([head, how, dir], i) => {
    const x = 0.6 + (i % 2) * 4.45, y = 1.3 + Math.floor(i / 2) * 1.25;
    box(s, [{ text: head + "　", options: { bold: true, fontSize: 14 } }, { text: dir, options: { fontSize: 11, color: C.accent1, bold: true, breakLine: true } },
      { text: how, options: { fontSize: 11, color: C.text2 } }], x, y, 4.3, 1.05, { align: "left", margin: 0.14, fill: { color: i === 1 ? C.background2 : C.background1 }, line: { color: C.accent1, width: i === 1 ? 2.25 : 1 }, objectName: `objective ${i + 1}` });
  });
  text(s, "為什麼不加權？", { x: 0.6, y: 3.9, w: 2.0, h: 0.35, fontSize: 14, bold: true, color: C.accent1 });
  text(s, "勝率和速度互相衝突：早出發快但容易輸，晚出發穩但慢。權重先定，等於先替你選好取捨。NSGA-II 先找出所有沒被全面比下去的方案（前緣），最後才挑。", { x: 2.6, y: 3.9, w: 6.8, h: 0.75, fontSize: 12 });
  text(s, "最後挑：前緣裡「平均每贏一場最快」的；輸一場算 48,000 幀，所以它同時懲罰輸和慢。", { x: 0.6, y: 4.7, w: 8.8, h: 0.4, fontSize: 12, bold: true });
  source(s, "48,000 幀 ≈ 38 分鐘：以前實機輸掉的場次平均拖到這裡（20.8 幀／秒）");
  s.addNotes("（約 50 秒）每個方案算四個目標：勝率、平均每贏一場的時間、花費、打贏時剩多少兵。第二個最重要，它把勝率和速度合在一起：贏的場次照實際的幀數算，輸一場算 48,000 幀，大約是以前輸的場次平均拖到的時間，再除以贏的場數。所以一個方案如果很快但常輸，這個數字反而會變大。為什麼不直接加權成一個分數？因為勝率和速度是衝突的，權重先定好，等於先替我選了取捨。NSGA-II 會先找出所有沒有被其他方案全面比下去的方案，叫前緣，最後我才從前緣裡挑平均每贏一場最快的那個。");
}

// ================================================================ 10. parameters
{
  const s = slide("NSGA-II 搜尋", "訓練（搜尋）參數");
  const hdr = (t) => ({ text: t, options: { bold: true, color: HEX.lt1, fill: { color: HEX.accent1 } } });
  const rows = [
    [hdr("項目"), hdr("設定")],
    ["族群／代數", `${SET.pop_size} 個方案 × ${SET.generations} 代，隨機種子 ${SET.seed}`],
    ["排序", "快速非支配排序＋擁擠距離（NSGA-II）"],
    ["限制條件", "Deb 可行性規則：可行的永遠贏不可行的；都不可行比違反多少"],
    ["選擇", `二元競賽選擇（${SET.tournament} 選 1，先比前緣層級再比擁擠距離）`],
    ["交配", `交配率 ${SET.crossover_rate}；每格各 50% 取自父或母（均勻交配）`],
    ["突變", "每個子代 1–2 次：40% 某格 ±1、40% 少 1 隻換成等值的另一種、20% 重設為 0–4"],
    ["初始族群（TopK）", `${fmt(SET.known_plans)} 個已知方案先評分，取前 ${SET.top_k} 個（族群的 1/4），其餘隨機`],
    ["評分", `每個方案和 ${RUN.games.length} 場 AI 逐場模擬；輸一場算 ${fmt(SET.fail_frames)} 幀`],
    ["計算量", `${SET.workers} 核心平行，40 代約 8.3 小時（每代約 12 分鐘）`],
  ].map((r, i) => i === 0 ? r : r.map((c, j) => ({ text: c, options: { bold: j === 0, color: j === 0 ? HEX.dk2 : HEX.dk1 } })));
  s.addTable(rows, { x: 0.6, y: 1.25, w: 8.8, colW: [1.9, 6.9], fontSize: 11.5, fontFace: "Microsoft JhengHei",
    border: { type: "solid", color: "E5E7EB", pt: 0.75 }, rowH: 0.36, valign: "middle", margin: 0.05, objectName: "parameters" });
  source(s, `results/soviet_vs_hard_robust_20261213_131002.json（settings）；程式 commit ${SET.commit}`);
  s.addNotes("（約 45 秒）這是搜尋的參數。族群 60 個方案、跑 40 代。排序用 NSGA-II 標準的非支配排序加擁擠距離；限制條件用 Deb 的規則，可行的方案永遠贏不可行的，兩個都不可行就比誰違反得少，這樣不用像論文一樣調懲罰權重。選擇是二元競賽，交配率 0.7、每一格各一半機率來自父或母。突變我設計了一種「換兵」：少一隻某種兵，換成等值的另一種，這樣總花費不變，只改組成。初始族群用 TopK：1,299 個已知方案先評分，取前 15 個。每個方案要和 76 場 AI 逐場模擬，12 核心平行，40 代跑了大約 8 個多小時。");
}

// ================================================================ 11. convergence
{
  const s = slide("NSGA-II 搜尋", "收斂過程：第 13 代就找到最後的方案");
  const labels = GENS.map((g) => String(g.generation));
  s.addChart(pres.charts.LINE, [{ name: "每贏一場（千幀）", labels, values: GENS.map((g) => +(g.best_frames_per_win / 1000).toFixed(1)) }], {
    x: 0.5, y: 1.25, w: 4.5, h: 3.2, chartColors: [HEX.accent1], lineSize: 2, lineDataSymbol: "none", showLegend: false,
    valAxisMinVal: 30, valAxisMaxVal: 48, valAxisLabelFormatCode: "0", catAxisLabelFrequency: 5, showCatAxisTitle: true, catAxisTitle: "代",
    title: "前緣中最快的方案：平均每贏一場（千幀）", ...AXIS, objectName: "convergence frames",
  });
  s.addChart(pres.charts.LINE, [
    { name: "最快方案的勝率", labels, values: GENS.map((g) => Math.round(g.its_win_rate * 100)) },
    { name: "前緣大小（個）", labels, values: GENS.map((g) => g.front_size) },
  ], {
    x: 5.0, y: 1.25, w: 4.5, h: 3.2, chartColors: [HEX.accent5, HEX.accent4], lineSize: 2, lineDataSymbol: "none",
    showLegend: true, legendPos: "b", valAxisMinVal: 0, valAxisMaxVal: 100, catAxisLabelFrequency: 5, showCatAxisTitle: true, catAxisTitle: "代",
    title: "勝率（%）與前緣大小", ...AXIS, objectName: "convergence win rate",
  });
  const g0 = GENS[0], g13 = GENS.find((g) => g.best_frames_per_win === PICK.mean_frame || Math.round(g.best_frames_per_win) === Math.round(PICK.mean_frame));
  text(s, `第 0 代 ${fmt(g0.best_frames_per_win)} 幀（勝率 ${pct(g0.its_win_rate)}）→ 第 ${g13.generation} 代 ${fmt(g13.best_frames_per_win)} 幀（${pct(g13.its_win_rate)}），快 ${Math.round((1 - g13.best_frames_per_win / g0.best_frames_per_win) * 100)}%；前緣從 5 個長到 60 個`, { x: 0.6, y: 4.55, w: 8.8, h: 0.55, fontSize: 12, bold: true });
  source(s, "results/soviet_vs_hard_robust_20261213_131002_generations.csv（每代一列）");
  s.addNotes(`（約 45 秒）這是每一代的紀錄。左圖是前緣裡最快的方案，平均每贏一場要幾千幀：第 0 代是 TopK 加隨機，大約 4 萬 6 千幀；第 2 代掉到 3 萬 6，第 ${g13.generation} 代到 3 萬 4 千 9，之後就沒再進步。右圖綠線是這個方案的勝率，從 68% 爬到 88%；橘線是前緣有幾個方案，從 5 個一路長到 60 個，也就是整個族群都在前緣上。最快的不再進步，但前緣持續變大，代表後面的代數在補齊各種取捨，例如更便宜但勝率低一點的方案。`);
}

// ================================================================ 12. Pareto front
{
  const s = slide("NSGA-II 搜尋", "最後的前緣：勝率和時間的取捨");
  const pts = FRONT.map((p, i) => ({ x: Math.round(p.win_rate * 100), y: +(Math.min(p.mean_frame, 160000) / 1000).toFixed(1), pick: i === RUN.chosen }));
  const base = { x: Math.round(BASE_TRAIN.win_rate * 100), y: +(BASE_TRAIN.per_win / 1000).toFixed(1) };
  const xs = [...pts.map((p) => p.x), base.x];
  s.addChart(pres.charts.SCATTER, [
    { name: "X", values: xs },
    { name: "前緣上的方案", values: [...pts.map((p) => (p.pick ? null : p.y)), null] },
    { name: "選中的方案", values: [...pts.map((p) => (p.pick ? p.y : null)), null] },
    { name: "手挑的天啟 10 台（基準）", values: [...pts.map(() => null), base.y] },
  ], {
    x: 0.5, y: 1.25, w: 5.6, h: 3.85, chartColors: [HEX.accent3, HEX.accent1, HEX.accent2], lineSize: 0,
    lineDataSymbol: "circle", lineDataSymbolSize: 8, showLegend: true, legendPos: "b",
    valAxisMinVal: 0, valAxisMaxVal: 160, catAxisMinVal: 0, catAxisMaxVal: 100,
    showValAxisTitle: true, valAxisTitle: "平均每贏一場（千幀，越低越好）", showCatAxisTitle: true, catAxisTitle: "勝率（%，越右越好）",
    title: `前緣 ${FRONT.length} 個方案（搜尋用的 ${RUN.games.length} 場）`, ...AXIS, objectName: "pareto front",
  });
  const cheap = FRONT.filter((p) => p.win_rate >= 0.5).reduce((a, b) => (a.spent < b.spent || (a.spent === b.spent && a.win_rate >= b.win_rate) ? a : b));
  bullets(s, [
    ["右下角：", `選中的方案，勝率 ${pct(PICK.win_rate)}、每贏一場 ${fmt(PICK.mean_frame)} 幀`],
    ["往左上：", `越便宜勝率越低；勝率五成以上最便宜的花 ${fmt(cheap.spent)}、勝率 ${pct(cheap.win_rate)}；選中的花 ${fmt(PICK.spent)}`],
    ["紅點：", `原本手挑的方案（${pct(BASE_TRAIN.win_rate)}、${fmt(BASE_TRAIN.per_win)} 幀）：選中的方案勝率更高、也更快`],
    "前 7 名是同一個骨架：天啟 11–12、防空履帶車 10、V3 7，只差 1–2 台",
  ], { x: 6.3, y: 1.35, w: 3.15, h: 3.7, fontSize: 11.5 });
  source(s, "每贏一場超過 160 千幀的畫在最上緣；四個目標中只畫兩個，所以有些點看起來被比下去，其實是花費或剩餘兵力比較好");
  s.addNotes("（約 50 秒）這是最後一代的前緣，每個點是一個方案。橫軸是勝率，越右越好；縱軸是平均每贏一場的時間，越低越好，所以右下角最好。藍點是最後選中的方案，勝率 88%。往左上走的是比較便宜的方案，越便宜勝率越低：勝率還有五成以上的，最便宜要花三萬四左右，再便宜下去勝率就只剩個位數，所以前緣把「省錢」和「打得贏」之間的取捨整個攤開來。紅點是我原本手挑、實機在用的天啟十台方案，選中的方案勝率比它高、每贏一場也比它快，等於被搜尋出來的方案比下去了。圖上只畫了四個目標中的兩個，有些灰點看起來被比下去，其實是花費或剩餘兵力比較好。");
}

// ================================================================ 13. chosen plan
{
  const s = slide("NSGA-II 搜尋", "選中的方案");
  const a = PICK.army;
  const show = [["APOC", "天啟坦克"], ["HTK", "防空履帶車"], ["HTNK", "犀牛坦克"], ["E2", "動員兵"], ["SHK", "磁爆步兵"], ["BORIS", "菁英戰鬥兵"]];
  show.forEach(([id, name], i) => {
    const x = 0.6 + (i % 3) * 1.75, y = 1.35 + Math.floor(i / 3) * 1.35;
    s.addImage({ path: IMG(`units/${id}.png`), x, y, w: 0.85, h: 0.68, altText: `${name}的遊戲圖示`, objectName: `cameo ${id}` });
    text(s, `×${a[id]}`, { x: x + 0.92, y: y + 0.12, w: 0.75, h: 0.45, fontSize: 20, bold: true, color: C.accent1 });
    text(s, name, { x, y: y + 0.72, w: 1.6, h: 0.3, fontSize: 10, color: C.text2 });
  });
  text(s, `另有 V3 火箭車 ×${a.V3}、防空步兵 ×${a.FLAKT}`, { x: 0.6, y: 4.1, w: 5.0, h: 0.3, fontSize: 12 });
  text(s, `先蓋：採礦車 ×${PICK.early.HARV}、工程師 ×${PICK.early.SENGINEER}（佔油井）、工業工廠 ×${PICK.early.NAINDP}（之後的車輛便宜 25%）`, { x: 0.6, y: 4.45, w: 5.3, h: 0.6, fontSize: 12 });
  stat(s, 6.3, 1.35, 3.1, pct(PICK.win_rate), `模擬勝率（搜尋用的 ${RUN.games.length} 場）`);
  stat(s, 6.3, 2.5, 3.1, fmt(PICK.ready), `模擬蓋好的幀數（約 ${mins(PICK.ready)} 分鐘）`, C.text1);
  stat(s, 6.3, 3.65, 3.1, fmt(PICK.spent), "花費（遊戲幣）", C.text1);
  source(s, "數量不含開局送的單位；工業工廠：遊戲設定檔 rulesmd.ini 的 UnitsCostBonus=0.75");
  s.addNotes("（約 35 秒）這是最後選中的方案：天啟坦克 12 台當主力，防空履帶車 10 台擋困難 AI 的戰機，犀牛 4 台、V3 火箭車 7 台打建築，再加幾個步兵。開局先多蓋兩台採礦車、兩個工程師去佔油井多賺錢，再蓋工業工廠，之後的坦克和車輛都便宜 25%。模擬在搜尋用的 76 場裡勝率 88%，大約第 25,400 幀、也就是 20 分鐘左右蓋好出發。跟我原本手挑的方案比，它出發晚了大約 4 分鐘，但部隊大很多。");
}

// ================================================================ 14. held-out validation
pres.addSection({ title: "驗證" });
{
  const s = slide("驗證", "驗證 ①：換成搜尋沒看過的對局");
  const plans = [["v22_pick", "選中的方案"], ["v22_second", "前緣第 2 名"], ["live_APOC10", "手挑的天啟 10 台"]];
  s.addChart(pres.charts.BAR, [
    { name: `搜尋用的 ${cmp("v22_pick", "train").games} 場`, labels: plans.map((p) => p[1]), values: plans.map(([k]) => Math.round(cmp(k, "train").win_rate * 100)) },
    { name: `沒看過的 ${cmp("v22_pick", "held").games} 場（v14 以後）`, labels: plans.map((p) => p[1]), values: plans.map(([k]) => Math.round(cmp(k, "held").win_rate * 100)) },
  ], {
    x: 0.5, y: 1.25, w: 5.6, h: 3.85, barDir: "col", barGrouping: "clustered", chartColors: [HEX.accent3, HEX.accent1],
    showValue: true, dataLabelPosition: "outEnd", dataLabelFormatCode: '0"%"', valAxisMinVal: 0, valAxisMaxVal: 100,
    valAxisLabelFormatCode: '0"%"', showLegend: true, legendPos: "b", title: "模擬勝率", ...AXIS, objectName: "validation chart",
  });
  const drop = (k) => Math.round((cmp(k, "train").win_rate - cmp(k, "held").win_rate) * 100);
  bullets(s, [
    ["搜尋出來的：", `${pct(cmp("v22_pick", "held").win_rate)}，從搜尋用的對局掉 ${drop("v22_pick")} 個百分點`],
    ["手挑的：", `${pct(cmp("live_APOC10", "held").win_rate)}，掉 ${drop("live_APOC10")} 個百分點`],
    ["為什麼要留：", "像論文只在搜尋用的資料上比，看不出是不是只對這 76 場有效（過擬合）"],
    ["第 1、2 名差 1 場：", "模擬對單位順序敏感，差幾場分不出好壞"],
  ], { x: 6.3, y: 1.35, w: 3.15, h: 3.7, fontSize: 11.5 });
  source(s, "results/v22_compare_20261213.json；同一個模擬器，只換對手資料");
  s.addNotes("（約 45 秒）第一個驗證：換成搜尋時完全沒看過的 38 場，也就是 v14 以後的對局。灰色是搜尋用的 76 場，藍色是沒看過的。搜尋出來的方案從 88% 掉到 74%，掉了 14 個百分點；我原本手挑的方案從 78% 掉到 50%，掉了 28 個百分點。所以搜尋出來的方案不只是剛好適合那 76 場，換對手也比較穩。第一名和第二名在沒看過的對局上只差一場，模擬器對單位的順序有點敏感，差幾場我不會說哪個比較好。");
}

// ================================================================ 15. live games
{
  const s = slide("驗證", `驗證 ②：實機 ${LIVE_WINS.length} 戰 ${LIVE_WINS.length} 勝`);
  const labels = LIVE.map((g) => String(g.game));
  s.addChart(pres.charts.BAR, [
    { name: "部隊出發", labels, values: LIVE.map((g) => +(g.depart / 1000).toFixed(1)) },
    { name: "獲勝", labels, values: LIVE.map((g) => +(g.victory / 1000).toFixed(1)) },
  ], {
    x: 0.5, y: 1.25, w: 5.8, h: 3.85, barDir: "col", barGrouping: "clustered", chartColors: [HEX.accent3, HEX.accent5],
    showValue: false, valAxisMinVal: 0, valAxisMaxVal: 40, valAxisLabelFormatCode: "0", showLegend: true, legendPos: "b",
    showValAxisTitle: true, valAxisTitle: "千幀", showCatAxisTitle: true, catAxisTitle: "場次", title: "實機對困難 AI（2026-12-14，連續 10 場）", ...AXIS, objectName: "live chart",
  });
  const dep = avg(LIVE.map((g) => g.depart)), win = avg(LIVE_WINS.map((g) => g.victory));
  stat(s, 6.55, 1.35, 2.9, `${LIVE_WINS.length}／${LIVE.length}`, "勝場（沒有輸、沒有逾時）", C.accent5);
  stat(s, 6.55, 2.45, 2.9, fmt(dep), `平均出發（模擬預測 ${fmt(PICK.ready)}）`, C.text1);
  stat(s, 6.55, 3.55, 2.9, fmt(win), `平均獲勝（約 ${mins(win)} 分鐘）`, C.text1);
  text(s, "模擬的進攻段比實機快約 3,000 幀，勝率卻偏保守", { x: 6.55, y: 4.7, w: 2.9, h: 0.45, fontSize: 10.5, color: C.text2 });
  source(s, "logs/series_v23_20261214.tsv；遊戲速度設定 3 約每秒 20.8 幀；之前手挑方案的實機有輸也有逾時");
  s.addNotes(`（約 45 秒）最後是實機。這個方案對困難 AI 連續打了 10 場，10 場全贏，沒有輸也沒有逾時。灰色是部隊出發的時間，平均第 ${fmt(dep)} 幀，跟模擬預測的 ${fmt(PICK.ready)} 幾乎一樣；綠色是獲勝的時間，平均第 ${fmt(win)} 幀，大約 ${mins(win)} 分鐘。模擬預測的獲勝比實機早大約 3,000 幀，這是已知的誤差，模擬器的進攻段偏快；但勝率反而偏保守，模擬說 74%，實機 10 場全贏。之前手挑的方案打得比較快，但實機有輸也有逾時。`);
}

// ================================================================ 16. video
{
  const s = slide("驗證", "實機影片：從開局建造到打贏");
  const cover = V + "dash_hard_v22_cover.png";
  const video = V + "dash_hard_v22.mp4";
  if (fs.existsSync(video)) {
    s.addMedia({ type: "video", path: video, cover: fs.existsSync(cover) ? "data:image/png;base64," + fs.readFileSync(cover).toString("base64") : undefined,
      x: 1.6, y: 1.2, w: 6.8, h: 3.825, objectName: "live video" });
  } else {
    text(s, "（影片 thesis/videos/dash_hard_v22.mp4 還沒產生）", { x: 1.4, y: 2.8, w: 7.2, h: 0.5, align: "center", color: C.accent3 });
  }
  source(s, "左上：實機畫面（1600×900）；右上：同一時刻的全圖俯視；下：兵力與 AI 剩餘建築。建造階段約 23 倍速、進攻約 8 倍速");
  s.addNotes("（約 60 秒，邊播邊講）這是另外錄的一場，用的是同一個方案。左上是實機畫面，右上是同一時刻的俯視圖，紅色是我方、藍色是 AI，下面是兵力和 AI 還剩幾棟建築。前段建造加速比較多：程式自己決定建造順序、佔油井、蓋工業工廠；部隊蓋好後一起出發，到 AI 基地外集合，到齊才進攻。可以看下面 AI 建築的數字一路往下掉，直到 AI 被擊敗。");
}

// ================================================================ 17. wrap-up
pres.addSection({ title: "總結" });
{
  const s = slide("總結", "總結與限制");
  text(s, "做到的", { x: 0.6, y: 1.3, w: 4.2, h: 0.35, fontSize: 16, bold: true, color: C.accent1 });
  bullets(s, [
    ["資料先算好：", "實機紀錄校正模擬器，看誤差最大的幾段補機制"],
    ["ξ、TopK 搬過來：", "真實 AI 時間軸當對手；已知方案取前 15 個當起點"],
    ["多目標：", "NSGA-II 攤開勝率、時間、花費的取捨，最後才挑"],
    ["驗證三層：", `搜尋用 ${pct(PICK.win_rate)} → 沒看過的 ${pct(cmp("v22_pick", "held").win_rate)} → 實機 ${LIVE_WINS.length}/${LIVE.length}`],
  ], { x: 0.6, y: 1.75, w: 4.3, h: 2.6, fontSize: 12 });
  text(s, "限制", { x: 5.2, y: 1.3, w: 4.2, h: 0.35, fontSize: 16, bold: true, color: C.accent2 });
  bullets(s, [
    "只有一張地圖、一個出生點、對手都是美國困難 AI",
    "模擬的進攻段偏快約 3,000 幀；對單位順序敏感",
    "還沒在同樣評估次數下和隨機搜尋比",
    "方案開打前就定死，不會依對手兵種調整",
  ], { x: 5.2, y: 1.75, w: 4.2, h: 2.6, fontSize: 12 });
  text(s, "謝謝大家", { x: 0.6, y: 4.4, w: 8.8, h: 0.6, fontSize: 24, bold: true, color: C.text1, align: "center" });
  s.addNotes("（約 40 秒）總結：我照論文「資料先算好、演算法再找答案」的想法，先用實機紀錄把模擬器校正到跟實機對得上；論文的 ξ 換成真實 AI 的時間軸、TopK 換成已知方案取前 15 個；搜尋改用 NSGA-II，把勝率、時間、花費的取捨攤開再挑。最後驗證了三層：搜尋用的對局 88%、沒看過的對局 74%、實機 10 戰 10 勝。限制也很清楚：只在一張地圖、對同一種 AI；模擬的進攻段偏快；還沒跟同樣評估次數的隨機搜尋比；方案開打前就定死，不會看對手調整，這是之後可以做的。謝謝大家。");
}

pres.writeFile({ fileName: OUT }).then(() => applyTheme(OUT, THEME)).then(() => console.log("wrote " + OUT));
