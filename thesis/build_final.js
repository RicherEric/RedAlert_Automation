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

// 主線：第 2 頁拋出兩個問題（怎麼評分、怎麼找），之後依序 ① 評分 → ② 搜尋 → ③ 驗證，
// 右上角的三格標出講到哪一步；每頁底下一句「→」接到下一頁要回答的問題。
const STEPS = ["① 評分", "② 搜尋", "③ 驗證"];
const crumb = (s, k) => STEPS.forEach((t, i) => s.addText(t, {
  shape: pres.shapes.ROUNDED_RECTANGLE, rectRadius: 0.06, x: 7.3 + i * 0.72, y: 0.47, w: 0.66, h: 0.32, margin: 0,
  fill: { color: i === k ? C.accent1 : C.background1 }, line: { color: i === k ? C.accent1 : C.accent3, width: 0.75 },
  fontSize: 9.5, bold: i === k, color: i === k ? C.background1 : C.accent3, align: "center", valign: "middle", objectName: `step chip ${i + 1}`,
}));
const next = (s, t) => text(s, t, { x: 0.6, y: 4.78, w: 8.8, h: 0.32, fontSize: 12.5, bold: true, color: C.accent1 });

// ================================================================ 1. title (~10 s)
pres.addSection({ title: "問題" });
{
  const s = pres.addSlide({ masterName: "TITLE", sectionTitle: "問題" });
  s.addText("用演化演算法，讓程式自己打贏紅色警戒 2 的困難 AI", { placeholder: "title" });
  s.addText([
    { text: "期末報告", options: { breakLine: true, bold: true } },
    { text: "報告人：M1527488 柯義詮" },
  ], { placeholder: "body" });
  s.addImage({ path: IMG("Cncyr-cover.jpg"), x: 7.07, y: 1.3, w: 2.0, h: 2.52, altText: "紅色警戒 2：尤里的復仇 遊戲封面", objectName: "yr cover" });
  text(s, "紅色警戒 2：尤里的復仇", { x: 6.6, y: 3.9, w: 2.93, h: 0.3, fontSize: 10, color: C.accent3, align: "center" });
  text(s, "封面圖片來源：Wikipedia（合理使用）", { x: 6.6, y: 5.2, w: 2.93, h: 0.25, fontSize: 8, color: C.accent3, align: "center" });
  s.addNotes("（約 10 秒）大家好，我這學期做的是：讓程式自己去打紅色警戒 2 裡最難的困難 AI，而且要打贏。蓋什麼兵、蓋幾隻，不是我決定的，是演算法自己找出來的。");
}

// ================================================================ 2. the problem → two questions (~25 s)
{
  const s = slide("問題", "要決定的事：蓋什麼兵、各蓋幾隻");
  const units = [["APOC", "天啟坦克"], ["HTK", "防空履帶車"], ["HTNK", "犀牛坦克"], ["E2", "動員兵"], ["SHK", "磁爆步兵"], ["BORIS", "菁英戰鬥兵"]];
  units.forEach(([id, name], i) => {
    const x = 0.6 + (i % 3) * 1.45, y = 1.3 + Math.floor(i / 3) * 1.15;
    s.addImage({ path: IMG(`units/${id}.png`), x, y, w: 0.85, h: 0.68, altText: `${name}的遊戲圖示`, objectName: `cameo ${id}` });
    text(s, name, { x, y: y + 0.72, w: 1.4, h: 0.3, fontSize: 10, color: C.text2 });
  });
  text(s, `${SET.candidates.length} 種兵各蓋幾隻，加上開局要不要先多蓋採礦車、工程師……\n一個方案 = 26 個數字`, { x: 0.6, y: 3.75, w: 4.2, h: 0.8, fontSize: 12.5 });
  text(s, "卡在兩個問題", { x: 5.2, y: 1.3, w: 4.2, h: 0.35, fontSize: 14, bold: true, color: C.text1 });
  const qs = [
    ["① 怎麼知道一個方案好不好？", "實機一場 25 分鐘，不可能每個都真的去打", "→ 做一個跟實機對得上的模擬器"],
    ["② 怎麼找出好的方案？", "想打得贏、又想省錢打得快，這幾件事會互相打架", "→ 用 NSGA-II，不先決定誰比較重要"],
  ];
  qs.forEach(([q, why, ans], i) => box(s, [
    { text: q, options: { bold: true, fontSize: 13, breakLine: true } },
    { text: why, options: { fontSize: 11, color: C.text2, breakLine: true } },
    { text: ans, options: { fontSize: 11.5, bold: true, color: C.accent1 } },
  ], 5.2, 1.75 + i * 1.45, 4.2, 1.25, { align: "left", margin: 0.14, objectName: `question ${i + 1}` }));
  next(s, "最後再加 ③ 驗證：拿到沒看過的對局和實機上，確認不是只在模擬器裡好看");
  source(s, "圖示為遊戲內單位圖示（合理使用）；蓋的先後順序交給另一個訓練好的模型，不在這次要找的範圍");
  s.addNotes("（約 25 秒）我要決定的事很單純：13 種兵各蓋幾隻，加上開局要不要先多蓋採礦車、工程師，一共 26 個數字。但卡在兩個問題。第一，怎麼知道一個方案好不好？實機一場要 25 分鐘，不可能每個都去打，所以我要先做一個準的模擬器。第二，怎麼找？我想打得贏、又想省錢、打得快，這幾件事會互相打架，所以我用 NSGA-II。最後當然要驗證。接下來就照這三步講。");
}

// ================================================================ 3. ① scoring: the simulator (~30 s)
pres.addSection({ title: "方法" });
{
  const s = slide("方法", "① 評分：先讓模擬器跟實機對得上");
  crumb(s, 0);
  s.addChart(pres.charts.BAR, [{ name: "我方損失 R²", labels: ["第一版", "＋風暴", "＋戰機彈藥", "＋駐軍等"], values: [0.09, 0.15, 0.27, 0.48] }], {
    x: 0.5, y: 1.2, w: 4.6, h: 3.5, barDir: "col", chartColors: [HEX.accent1], showValue: true, dataLabelPosition: "outEnd",
    dataLabelFormatCode: "0.00", valAxisMinVal: 0, valAxisMaxVal: 0.6, valAxisLabelFormatCode: "0.0", showLegend: false, catAxisLabelRotate: 0,
    title: "猜 30 秒內我方損失，猜得多準（R²）", ...AXIS, objectName: "calibration chart",
  });
  bullets(s, [
    ["資料：", "程式自己打了 117 場，每秒記一次全場"],
    ["怎麼比：", "拿實機某一刻丟進模擬器跑 30 秒，跟實際比"],
    ["怎麼改：", "去看差最多的那幾段 → 原來 AI 的閃電風暴在轟我基地，模擬器沒做 → 補上"],
    ["AI 怎麼走：", "手寫規則 R² −3.1，比假設它不動還差 → 改用 LightGBM 學，0.80"],
  ], { x: 5.4, y: 1.3, w: 4.0, h: 3.4, fontSize: 12 });
  next(s, `→ 每個方案就在模擬器裡跟 ${RUN.games.length} 場真實 AI 各打一次，得到分數（另外 38 場先藏起來）`);
  source(s, "R² 都用沒參與校正的對局來算：1 代表完全猜中，0 代表跟只猜平均一樣");
  s.addNotes(`（約 30 秒）先講第一步：評分。程式自己打了 117 場，每秒記一次全場。我拿實機的某一刻丟進模擬器跑 30 秒，看跟實際差多少，一開始 R² 只有 0.09。我沒有去亂調參數，而是去看差最多的那幾段發生什麼事，結果是 AI 的閃電風暴在轟我的基地，模擬器根本沒做這個。一個一個補，補到 0.48。AI 怎麼走路也一樣，改成用 LightGBM 學。模擬器夠準之後，每個方案就在模擬器裡跟 ${RUN.games.length} 場真實的 AI 各打一次，另外 38 場我先藏起來，最後拿來考試。`);
}

// ================================================================ 4. ② search: what NSGA-II does (~35 s)
{
  const s = slide("方法", "② 搜尋：目標會打架，就先不選");
  crumb(s, 1);
  const X0 = 0.95, X1 = 4.45, Y0 = 1.55, Y1 = 4.05;
  const px = (f) => X0 + f * (X1 - X0), py = (f) => Y1 - f * (Y1 - Y0);
  s.addShape(pres.shapes.LINE, { x: X0, y: Y1, w: X1 - X0, h: 0, line: { color: C.text2, width: 1.25, endArrowType: "triangle" }, objectName: "x axis" });
  s.addShape(pres.shapes.LINE, { x: X0, y: Y0, w: 0, h: Y1 - Y0, line: { color: C.text2, width: 1.25, beginArrowType: "triangle" }, objectName: "y axis" });
  text(s, "花費 →（越左越省）", { x: X1 - 1.8, y: Y1 + 0.06, w: 1.8, h: 0.25, fontSize: 9.5, color: C.text2, align: "right" });
  text(s, "勝率 ↑", { x: X0 - 0.45, y: Y0 - 0.3, w: 0.8, h: 0.25, fontSize: 9.5, color: C.text2 });
  const layers = [
    { pts: [[0.08, 0.22], [0.25, 0.48], [0.42, 0.65], [0.62, 0.8], [0.86, 0.92]], color: C.accent1 },
    { pts: [[0.3, 0.27], [0.45, 0.46], [0.66, 0.6], [0.9, 0.72]], color: C.accent3 },
    { pts: [[0.52, 0.22], [0.78, 0.4]], color: C.background2 },
  ];
  layers.forEach((L, k) => L.pts.forEach(([fx, fy], i) => s.addShape(pres.shapes.OVAL, {
    x: px(fx) - 0.08, y: py(fy) - 0.08, w: 0.16, h: 0.16, fill: { color: L.color }, line: { color: k === 2 ? C.accent3 : L.color, width: 0.75 },
    objectName: `layer ${k + 1} point ${i + 1}`,
  })));
  text(s, "第 1 層 = 前緣", { x: px(0.08) + 0.1, y: py(0.92) - 0.05, w: 1.9, h: 0.25, fontSize: 10, bold: true, color: C.accent1 });
  text(s, "A", { x: px(0.25) - 0.4, y: py(0.48) - 0.12, w: 0.3, h: 0.25, fontSize: 11, bold: true, color: C.accent1, align: "right" });
  text(s, "B", { x: px(0.45) + 0.1, y: py(0.46) - 0.05, w: 0.3, h: 0.25, fontSize: 11, bold: true, color: C.text2 });
  text(s, [{ text: "● 第 1 層　", options: { color: C.accent1 } }, { text: "● 第 2 層　", options: { color: C.accent3 } }, { text: "○ 第 3 層　", options: { color: C.accent3 } }, { text: "（示意圖）", options: { color: C.accent3 } }],
    { x: X0, y: Y1 + 0.38, w: 3.6, h: 0.25, fontSize: 9.5 });

  text(s, [
    { text: "B 比 A 貴、勝率又沒比較高 → B 被比下去，可以丟。", options: { breakLine: true } },
    { text: "但前緣上的方案，一個便宜、一個勝率高，誰都沒有全面贏誰 → 都留著。", options: { breakLine: true } },
  ], { x: 5.0, y: 1.3, w: 4.4, h: 1.2, fontSize: 12 });
  text(s, "每一代：", { x: 5.0, y: 2.55, w: 4.4, h: 0.3, fontSize: 12.5, bold: true, color: C.accent1 });
  bullets(s, [
    "60 個方案配對、混合、突變，生出 60 個新的",
    "120 個一起分層，從第 1 層開始留，留滿 60 個",
    "同一層留不下時，留旁邊比較空的，讓方案分散",
  ], { x: 5.0, y: 2.9, w: 4.4, h: 1.75, fontSize: 12 });
  next(s, "→ 不用事先決定「勝率和花費哪個重要」，跑完再從前緣裡挑");
  source(s, "NSGA-II：Deb 等人 2002 年提出的多目標演化演算法；「旁邊比較空」就是擁擠距離");
  s.addNotes("（約 35 秒）第二步是找。問題是目標會打架：想贏就要多花錢、晚出門。NSGA-II 的做法是先不選。看左邊這張示意圖：B 比 A 貴、勝率又沒比較高，B 就被比下去，可以丟。但藍色這一排，一個便宜、一個勝率高，誰都沒有全面贏誰，就全部留著，這一排叫前緣。每一代就是生出 60 個新方案，跟舊的一起分層，從第 1 層開始留，留不下的時候留旁邊比較空的，讓方案分散。所以我不用事先決定勝率跟花費哪個重要，跑完再挑。");
}

// ================================================================ 5. ② search: my settings (~25 s)
{
  const s = slide("方法", "② 搜尋：套到我的問題");
  crumb(s, 1);
  text(s, "每個方案打完 76 場，得到四個分數", { x: 0.6, y: 1.25, w: 4.3, h: 0.35, fontSize: 13, bold: true, color: C.text1 });
  const objs = [["勝率", "越高越好"], ["平均贏一場要多久", "越短越好"], ["花多少錢", "越少越好"], ["打完剩多少兵", "越多越好"]];
  objs.forEach(([head, dir], i) => {
    const x = 0.6 + (i % 2) * 2.15, y = 1.7 + Math.floor(i / 2) * 0.78;
    box(s, [{ text: head, options: { bold: true, fontSize: 12, breakLine: true } }, { text: dir, options: { fontSize: 10, color: C.accent1 } }],
      x, y, 2.05, 0.66, { fill: { color: i === 1 ? C.background2 : C.background1 }, line: { color: C.accent1, width: i === 1 ? 2.25 : 1 }, objectName: `objective ${i + 1}` });
  });
  text(s, "最後挑：平均贏一場最快的", { x: 0.6, y: 3.35, w: 4.3, h: 0.3, fontSize: 12.5, bold: true, color: C.accent1 });
  text(s, "輸一場直接算 48,000 幀（約 38 分鐘）。常輸的方案會被拉得很慢，所以又快又穩的才會勝出。", { x: 0.6, y: 3.7, w: 4.3, h: 0.8, fontSize: 11.5, color: C.text2 });
  const hdr = (t) => ({ text: t, options: { bold: true, color: HEX.lt1, fill: { color: HEX.accent1 } } });
  const rows = [
    [hdr("參數"), hdr("設定")],
    ["族群／代數", `${SET.pop_size} 個方案，跑 ${SET.generations} 代`],
    ["起點", `以前的 ${fmt(SET.known_plans)} 個方案挑最好的 ${SET.top_k} 個`],
    ["交配", `${Math.round(SET.crossover_rate * 100)}% 機率，每一格各從爸或媽拿`],
    ["突變", "某種兵 ±1、換成一樣貴的兵、或重設"],
    ["超過上限", "一律排在合格的後面"],
    ["花多久", "12 核心跑約 8 小時"],
  ].map((r, i) => i === 0 ? r : r.map((c, j) => ({ text: c, options: { bold: j === 0, color: j === 0 ? HEX.dk2 : HEX.dk1 } })));
  s.addTable(rows, { x: 5.2, y: 1.3, w: 4.2, colW: [1.1, 3.1], fontSize: 11, fontFace: "Microsoft JhengHei",
    border: { type: "solid", color: "E5E7EB", pt: 0.75 }, rowH: 0.42, valign: "middle", margin: 0.05, objectName: "parameters" });
  next(s, "→ 跑完 40 代，找到什麼？");
  source(s, "上限：最多 40 隻、要蓋得完；超過上限的處理是 Deb 的可行性規則；參數：results/soviet_vs_hard_robust_20261213_131002.json");
  s.addNotes("（約 25 秒）套到我的問題：每個方案打完 76 場，會得到四個分數，勝率、平均贏一場要多久、花多少錢、打完剩多少兵。跑完之後，我從前緣裡挑「平均贏一場最快」的那個。這裡輸一場直接算 48,000 幀，所以常輸的方案會被拉得很慢，又快又穩的才會勝出。右邊是參數：60 個方案跑 40 代，起點放了以前找過最好的 15 個，12 核心大概跑 8 個小時。");
}

// ================================================================ 6. ② search: result (~25 s)
pres.addSection({ title: "結果" });
{
  const s = slide("結果", "② 搜尋的結果：第 13 代就找到");
  crumb(s, 1);
  const labels = GENS.map((g) => String(g.generation));
  s.addChart(pres.charts.LINE, [{ name: "贏一場（千幀）", labels, values: GENS.map((g) => +(g.best_frames_per_win / 1000).toFixed(1)) }], {
    x: 0.5, y: 1.2, w: 4.4, h: 3.5, chartColors: [HEX.accent1], lineSize: 2, lineDataSymbol: "none", showLegend: false,
    valAxisMinVal: 30, valAxisMaxVal: 48, valAxisLabelFormatCode: "0", catAxisLabelFrequency: 5, showCatAxisTitle: true, catAxisTitle: "代",
    title: "每一代最快的方案，贏一場要多久（千幀）", ...AXIS, objectName: "convergence frames",
  });
  const pts = FRONT.map((p, i) => ({ x: Math.round(p.win_rate * 100), y: +(Math.min(p.mean_frame, 160000) / 1000).toFixed(1), pick: i === RUN.chosen }));
  const base = { x: Math.round(BASE_TRAIN.win_rate * 100), y: +(BASE_TRAIN.per_win / 1000).toFixed(1) };
  s.addChart(pres.charts.SCATTER, [
    { name: "X", values: [...pts.map((p) => p.x), base.x] },
    { name: "前緣", values: [...pts.map((p) => (p.pick ? null : p.y)), null] },
    { name: "挑中的", values: [...pts.map((p) => (p.pick ? p.y : null)), null] },
    { name: "我原本手挑的", values: [...pts.map(() => null), base.y] },
  ], {
    x: 5.0, y: 1.2, w: 4.5, h: 3.5, chartColors: [HEX.accent3, HEX.accent1, HEX.accent2], lineSize: 0,
    lineDataSymbol: "circle", lineDataSymbolSize: 7, showLegend: true, legendPos: "b",
    valAxisMinVal: 0, valAxisMaxVal: 160, catAxisMinVal: 0, catAxisMaxVal: 100,
    showValAxisTitle: true, valAxisTitle: "贏一場（千幀）", showCatAxisTitle: true, catAxisTitle: "勝率（%）",
    title: `最後的前緣 ${FRONT.length} 個方案：越右下越好`, ...AXIS, objectName: "pareto front",
  });
  const g0 = GENS[0], gb = GENS.find((g) => Math.round(g.best_frames_per_win) === Math.round(PICK.mean_frame));
  next(s, "→ 但這是在模擬器裡、而且對手都看過。換了對手、換到實機，還行嗎？");
  source(s, `第 0 代 ${fmt(g0.best_frames_per_win)} 幀、勝率 ${pct(g0.its_win_rate)} → 第 ${gb.generation} 代 ${fmt(gb.best_frames_per_win)} 幀、${pct(gb.its_win_rate)}；挑中的：天啟 ×${PICK.army.APOC}、防空履帶車 ×${PICK.army.HTK}、V3 ×${PICK.army.V3}…`);
  s.addNotes(`（約 25 秒）跑完的結果：左邊是每一代最快的方案，一開始贏一場要 4 萬 6 千幀，第 ${gb.generation} 代降到 3 萬 5 千，勝率從 68% 爬到 88%。右邊是最後的前緣，越右下越好；往左上是比較便宜、但比較常輸的方案，取捨都攤在這裡。藍點是我挑的，紅點是我自己原本手挑的，演算法找到的勝率更高也更快。但這些都是在模擬器裡，而且對手都看過，所以要驗證。`);
}

// ================================================================ 7. ③ validation (~25 s)
{
  const s = slide("結果", "③ 驗證：換對手考試，再上實機");
  crumb(s, 2);
  const plans = [["v22_pick", "NSGA-II 找的"], ["live_APOC10", "我原本手挑的"]];
  s.addChart(pres.charts.BAR, [
    { name: `找方案時用的 ${cmp("v22_pick", "train").games} 場`, labels: plans.map((p) => p[1]), values: plans.map(([k]) => Math.round(cmp(k, "train").win_rate * 100)) },
    { name: `藏起來的 ${cmp("v22_pick", "held").games} 場`, labels: plans.map((p) => p[1]), values: plans.map(([k]) => Math.round(cmp(k, "held").win_rate * 100)) },
  ], {
    x: 0.5, y: 1.2, w: 4.6, h: 3.5, barDir: "col", barGrouping: "clustered", chartColors: [HEX.accent3, HEX.accent1],
    showValue: true, dataLabelPosition: "outEnd", dataLabelFormatCode: '0"%"', valAxisMinVal: 0, valAxisMaxVal: 100,
    valAxisLabelFormatCode: '0"%"', showLegend: true, legendPos: "b", title: "換對手：模擬勝率", ...AXIS, objectName: "validation chart",
  });
  const dep = avg(LIVE.map((g) => g.depart)), win = avg(LIVE_WINS.map((g) => g.victory));
  text(s, "上實機：困難 AI 連打 10 場", { x: 5.5, y: 1.3, w: 3.9, h: 0.35, fontSize: 14, bold: true, color: C.accent1 });
  stat(s, 5.5, 1.75, 1.8, `${LIVE_WINS.length}／${LIVE.length}`, "全贏，沒輸也沒逾時", C.accent5);
  stat(s, 7.5, 1.75, 1.9, `${mins(win)} 分`, "平均多久打贏", C.text1);
  text(s, `出門時間：實機平均第 ${fmt(dep)} 幀，模擬猜 ${fmt(PICK.ready)}，幾乎一樣`, { x: 5.5, y: 3.05, w: 3.9, h: 0.6, fontSize: 12 });
  next(s, "→ 換了對手還是比較穩，實機也打得贏。來看其中一場");
  source(s, "藏起來的 38 場是後來才打的對局，找方案時完全沒用到；results/v22_compare_20261213.json、logs/series_v23_20261214.tsv");
  s.addNotes(`（約 25 秒）第三步驗證。先換對手考試：拿藏起來的 38 場，NSGA-II 找的從 88% 掉到 74%，我原本手挑的從 78% 直接掉到 50%，所以演算法找的換了對手比較穩。再上實機，對困難 AI 連打 10 場，10 場全贏，平均 ${mins(win)} 分鐘打完，出門時間也跟模擬猜的幾乎一樣。來看其中一場。`);
}

// ================================================================ 8. video (~90 s)
{
  const s = slide("結果", "實機影片：從開局一路打到贏");
  crumb(s, 2);
  const video = V + "dash_hard_v22_music.mp4", cover = V + "dash_hard_v22_music_cover.png";
  if (fs.existsSync(video)) {
    s.addMedia({ type: "video", path: video, cover: fs.existsSync(cover) ? "data:image/png;base64," + fs.readFileSync(cover).toString("base64") : undefined,
      x: 1.6, y: 1.2, w: 6.8, h: 3.825, objectName: "live video" });
  } else {
    text(s, "（影片 thesis/videos/dash_hard_v22_music.mp4 還沒產生）", { x: 1.4, y: 2.8, w: 7.2, h: 0.5, align: "center", color: C.accent3 });
  }
  source(s, "左上：遊戲畫面；右上：同一時間的全地圖（紅：我方，藍：AI）；下：雙方兵力。配樂：Frank Klepacki〈Grinder〉，紅色警戒 2 原聲帶");
  s.addNotes("（約 90 秒，影片有配樂、自己會播，不用一直講）左上是遊戲畫面，右上是同一時間的全地圖，紅色是我、藍色是 AI，下面是雙方兵力。前面一段是程式自己在蓋東西、派工程師去佔油井；兵蓋齊了就一起出門，先在 AI 基地外面集合，到齊才衝進去。可以看下面 AI 的建築數字一路往下掉，最後 AI 被打敗。");
}

// ================================================================ 9. wrap-up (~15 s)
pres.addSection({ title: "總結" });
{
  const s = slide("總結", "總結：兩個問題，三步解決");
  const rows = [
    ["① 評分", "怎麼知道方案好不好？", "用實機紀錄把模擬器校正到對得上（R² 0.09 → 0.48）"],
    ["② 搜尋", "目標互相打架怎麼找？", `NSGA-II 先留下前緣再挑，第 13 代勝率 ${pct(PICK.win_rate)}`],
    ["③ 驗證", "是不是只在模擬器裡好看？", `沒看過的對局 ${pct(cmp("v22_pick", "held").win_rate)}，實機 ${LIVE_WINS.length} 戰 ${LIVE_WINS.length} 勝`],
  ];
  rows.forEach(([tag, q, a], i) => {
    const y = 1.35 + i * 0.85;
    s.addText(tag, { shape: pres.shapes.ROUNDED_RECTANGLE, rectRadius: 0.06, x: 0.6, y, w: 1.1, h: 0.62, fill: { color: C.accent1 },
      color: C.background1, fontSize: 13, bold: true, align: "center", valign: "middle", margin: 0, objectName: `wrap tag ${i + 1}` });
    text(s, [{ text: q, options: { bold: true, breakLine: true } }, { text: a, options: { color: C.text2, fontSize: 12 } }], { x: 1.9, y: y + 0.02, w: 7.5, h: 0.62, fontSize: 13 });
  });
  text(s, "還沒做到的：只試過一張地圖、一種對手；方案開打前就固定，不會臨時改", { x: 0.6, y: 4.0, w: 8.8, h: 0.35, fontSize: 11.5, color: C.text2 });
  text(s, "謝謝大家", { x: 0.6, y: 4.5, w: 8.8, h: 0.55, fontSize: 24, bold: true, color: C.text1, align: "center" });
  s.addNotes("（約 15 秒）總結一下，一開始的兩個問題：怎麼評分，我用實機紀錄把模擬器校正到對得上；怎麼找，用 NSGA-II 先留下前緣再挑；最後驗證，換對手還是比較穩，實機 10 戰 10 勝。還沒做到的是換地圖、換對手。謝謝大家。");
}

pres.writeFile({ fileName: OUT }).then(() => applyTheme(OUT, THEME)).then(() => console.log("wrote " + OUT));
