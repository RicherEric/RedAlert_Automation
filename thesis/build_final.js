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
  s.addText("用演化演算法，讓程式自己打贏紅色警戒 2 的困難 AI", { placeholder: "title" });
  s.addText([
    { text: "期末報告", options: { breakLine: true, bold: true } },
    { text: "報告人：M1527488 柯義詮", options: { breakLine: true } },
    { text: " ", options: { breakLine: true, fontSize: 8 } },
    { text: "先讓模擬器跟實機對得上 → 用 NSGA-II 在模擬器裡找方案 → 拿回實機打" },
  ], { placeholder: "body" });
  s.addImage({ path: IMG("Cncyr-cover.jpg"), x: 7.07, y: 1.3, w: 2.0, h: 2.52, altText: "紅色警戒 2：尤里的復仇 遊戲封面", objectName: "yr cover" });
  text(s, "紅色警戒 2：尤里的復仇", { x: 6.6, y: 3.9, w: 2.93, h: 0.3, fontSize: 10, color: C.accent3, align: "center" });
  text(s, "封面圖片來源：Wikipedia（合理使用）", { x: 6.6, y: 5.2, w: 2.93, h: 0.25, fontSize: 8, color: C.accent3, align: "center" });
  s.addNotes("（約 10 秒）大家好，我這學期做的是：讓程式自己去打紅色警戒 2 裡最難的困難 AI，而且要打贏。蓋什麼兵、蓋幾隻，不是我決定的，是演算法自己找出來的。");
}

// ================================================================ 2. the problem (~20 s)
{
  const s = slide("問題", "要找的東西：蓋什麼兵、各蓋幾隻");
  const units = [["APOC", "天啟坦克"], ["HTK", "防空履帶車"], ["HTNK", "犀牛坦克"], ["E2", "動員兵"], ["SHK", "磁爆步兵"], ["BORIS", "菁英戰鬥兵"]];
  units.forEach(([id, name], i) => {
    const x = 0.6 + (i % 3) * 1.6, y = 1.3 + Math.floor(i / 3) * 1.15;
    s.addImage({ path: IMG(`units/${id}.png`), x, y, w: 0.85, h: 0.68, altText: `${name}的遊戲圖示`, objectName: `cameo ${id}` });
    text(s, name, { x, y: y + 0.72, w: 1.5, h: 0.3, fontSize: 10, color: C.text2 });
  });
  bullets(s, [
    ["部隊：", `${SET.candidates.length} 種兵，每種蓋幾隻`],
    ["開局：", "要不要先多蓋採礦車、工程師、工業工廠……"],
    ["上限：", `最多 ${SET.max_units} 隻，而且要蓋得完`],
  ], { x: 0.6, y: 3.7, w: 4.9, h: 1.4, fontSize: 12.5 });
  text(s, "想要：打得贏，而且越快越好", { x: 5.6, y: 1.3, w: 3.8, h: 0.4, fontSize: 15, bold: true, color: C.accent1 });
  bullets(s, [
    ["麻煩一：", "這兩件事會打架：早出門快，但兵少容易輸"],
    ["麻煩二：", "實機一場要 25 分鐘，不可能每個方案都真的打一次"],
    ["所以：", "先做一個跟實機差不多準的模擬器，在裡面試"],
  ], { x: 5.6, y: 1.85, w: 3.8, h: 3.2, fontSize: 12.5 });
  source(s, "合起來一個方案是 26 個整數；圖示為遊戲內單位圖示（合理使用）；蓋的先後順序交給另一個訓練好的模型");
  s.addNotes("（約 20 秒）我要找的其實很單純：13 種兵各蓋幾隻，開局要不要先多蓋幾台採礦車、工程師。麻煩的地方有兩個：第一，打得贏跟打得快會打架，早點出門快，可是兵少容易輸；第二，實機一場要 25 分鐘，不可能每個方案都真的去打。所以我先做了一個模擬器，在裡面試。");
}

// ================================================================ 3. architecture (~25 s)
{
  const s = slide("問題", "整個流程：先備料，再開始找");
  s.addShape(pres.shapes.RECTANGLE, { x: 0.45, y: 1.2, w: 4.6, h: 3.55, fill: { color: C.background2 }, line: { type: "none" }, objectName: "prep lane" });
  text(s, "開始找之前，先準備好的東西", { x: 0.55, y: 1.25, w: 4.4, h: 0.3, fontSize: 11, bold: true, color: C.text2 });
  box(s, two("117 場實機紀錄", "程式自己打，每秒記一次"), 0.6, 1.65, 1.75, 0.85, { objectName: "data box" });
  box(s, two("模擬器", "用紀錄校正到跟實機對得上"), 2.95, 1.65, 1.95, 0.85, { objectName: "sim box" });
  box(s, two("76 場 AI 的動態", "AI 每一刻有什麼，拿來當對手"), 2.95, 2.7, 1.95, 0.85, { objectName: "opponent box" });
  box(s, two("15 個好起點", "從以前的 1,299 個方案挑"), 2.95, 3.75, 1.95, 0.85, { objectName: "topk box" });
  arrow(s, 2.35, 2.07, 0.6, 0, { objectName: "data to sim" });
  arrow(s, 2.35, 2.2, 0.6, 0.92, { objectName: "data to opponents" });
  text(s, "另外 38 場先藏起來，最後拿來考試", { x: 0.6, y: 2.75, w: 1.75, h: 0.8, fontSize: 10, color: C.accent4, bold: true });
  text(s, "NSGA-II：一代一代改良", { x: 5.4, y: 1.25, w: 3.5, h: 0.3, fontSize: 11, bold: true, color: C.text2 });
  const steps = [["60 個方案", null], ["每個都跟 76 場 AI 打一輪", "在模擬器裡打"], ["排名次：誰被誰比下去", null], ["好的當爸媽，混合、突變出下一代", null]];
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
  box(s, "挑出最好的一個 → 藏起來的 38 場 → 實機", 5.4, y + 0.05, 3.3, 0.42, { fontSize: 10.5, bold: true, color: C.accent1, fill: { color: C.background2 }, objectName: "output" });
  source(s, "實機紀錄只讀記憶體，不改遊戲；只跟電腦 AI 打遭遇戰");
  s.addNotes("（約 25 秒）整個流程分兩半。左邊是開始找之前先準備的：程式自己打了 117 場，每秒記一次全場，拿來校正模擬器；其中 76 場 AI 的動態直接當對手；另外 38 場我故意藏起來，最後拿來考試。右邊就是 NSGA-II，60 個方案每個都在模擬器裡跟 76 場 AI 打一輪，排名次、挑好的混合突變，這樣跑 40 代。");
}

// ================================================================ 4. simulator (~20 s)
pres.addSection({ title: "方法" });
{
  const s = slide("方法", "模擬器要先夠準：哪裡差最多就補哪裡");
  s.addChart(pres.charts.BAR, [{ name: "我方損失 R²", labels: ["第一版", "＋風暴", "＋戰機彈藥", "＋駐軍等"], values: [0.09, 0.15, 0.27, 0.48] }], {
    x: 0.5, y: 1.25, w: 5.2, h: 3.8, barDir: "col", chartColors: [HEX.accent1], showValue: true, dataLabelPosition: "outEnd",
    dataLabelFormatCode: "0.00", valAxisMinVal: 0, valAxisMaxVal: 0.6, valAxisLabelFormatCode: "0.0", showLegend: false, catAxisLabelRotate: 0,
    title: "猜 30 秒內我方會損失多少，猜得多準（R²）", ...AXIS, objectName: "calibration chart",
  });
  bullets(s, [
    "拿實機的某個瞬間丟進模擬器跑 30 秒，看跟實際差多少",
    "去看差最多的那幾段：原來是 AI 的閃電風暴在轟我的基地，模擬器根本沒做 → 補上",
  ], { x: 6.0, y: 1.3, w: 3.4, h: 1.75, fontSize: 12 });
  text(s, "AI 怎麼走：用學的", { x: 6.0, y: 3.1, w: 3.4, h: 0.35, fontSize: 13, bold: true, color: C.accent1 });
  text(s, [
    { text: "手寫規則 R² ", options: { color: C.text2 } }, { text: "−3.1", options: { bold: true, color: C.accent2 } },
    { text: " → LightGBM ", options: { color: C.text2 } }, { text: "0.80", options: { bold: true, color: C.accent1, breakLine: true } },
    { text: "我原本寫「衝向最近的敵人」，結果比假設它不動還不準；AI 大部分時間其實站著不動", options: { fontSize: 11, color: C.text2 } },
  ], { x: 6.0, y: 3.5, w: 3.5, h: 1.3, fontSize: 13 });
  source(s, "都用沒參與校正的對局來算；R² = 1 代表完全猜中，0 代表跟只猜平均一樣");
  s.addNotes("（約 20 秒）模擬器不準，後面找到的東西就沒意義。我的做法是：拿實機的某個瞬間丟進模擬器跑 30 秒，看差多少。一開始 R² 只有 0.09，我就去看差最多的那幾段到底發生什麼事，結果是 AI 的閃電風暴在轟我的基地，模擬器根本沒做這個。這樣一個一個補，補到 0.48。AI 怎麼走路也一樣，我手寫的規則比假設它不動還差，最後改成用 LightGBM 從紀錄學。");
}

// ================================================================ 5. what NSGA-II is (~35 s)
{
  const s = slide("方法", "NSGA-II 在做什麼：不急著選出唯一的最好");
  // illustration: cost (x, left is cheaper) vs win rate (y, up is better); three layers of plans
  const X0 = 0.95, X1 = 4.45, Y0 = 1.55, Y1 = 4.3;
  const px = (f) => X0 + f * (X1 - X0), py = (f) => Y1 - f * (Y1 - Y0);
  s.addShape(pres.shapes.LINE, { x: X0, y: Y1, w: X1 - X0, h: 0, line: { color: C.text2, width: 1.25, endArrowType: "triangle" }, objectName: "x axis" });
  s.addShape(pres.shapes.LINE, { x: X0, y: Y0, w: 0, h: Y1 - Y0, line: { color: C.text2, width: 1.25, beginArrowType: "triangle" }, objectName: "y axis" });
  text(s, "花費 →（越左越省）", { x: X1 - 1.8, y: Y1 + 0.06, w: 1.8, h: 0.25, fontSize: 9.5, color: C.text2, align: "right" });
  text(s, "勝率 ↑", { x: X0 - 0.45, y: Y0 - 0.3, w: 0.8, h: 0.25, fontSize: 9.5, color: C.text2 });
  const layers = [
    { pts: [[0.08, 0.22], [0.25, 0.48], [0.42, 0.65], [0.62, 0.8], [0.86, 0.92]], color: C.accent1, name: "第 1 層" },
    { pts: [[0.3, 0.27], [0.45, 0.46], [0.66, 0.6], [0.9, 0.72]], color: C.accent3, name: "第 2 層" },
    { pts: [[0.52, 0.22], [0.78, 0.4]], color: C.background2, name: "第 3 層" },
  ];
  layers.forEach((L, k) => L.pts.forEach(([fx, fy], i) => s.addShape(pres.shapes.OVAL, {
    x: px(fx) - 0.08, y: py(fy) - 0.08, w: 0.16, h: 0.16, fill: { color: L.color }, line: { color: k === 2 ? C.accent3 : L.color, width: 0.75 },
    objectName: `layer ${k + 1} point ${i + 1}`,
  })));
  text(s, "第 1 層 = 前緣\n沒有人比它們全面好", { x: px(0.08) + 0.1, y: py(0.92) - 0.1, w: 1.9, h: 0.5, fontSize: 10, bold: true, color: C.accent1 });
  text(s, "B", { x: px(0.45) + 0.1, y: py(0.46) - 0.05, w: 0.3, h: 0.25, fontSize: 11, bold: true, color: C.text2 });
  text(s, "A", { x: px(0.25) - 0.4, y: py(0.48) - 0.12, w: 0.3, h: 0.25, fontSize: 11, bold: true, color: C.accent1, align: "right" });
  text(s, "B 比 A 貴、勝率又沒比較高 → B 被 A 比下去", { x: X0, y: Y1 + 0.36, w: 3.6, h: 0.3, fontSize: 10.5, color: C.text2 });
  text(s, [{ text: "● 第 1 層　", options: { color: C.accent1 } }, { text: "● 第 2 層　", options: { color: C.accent3 } }, { text: "○ 第 3 層", options: { color: C.accent3 } }], { x: X0, y: Y1 + 0.66, w: 3.6, h: 0.25, fontSize: 10 });
  text(s, "示意圖", { x: X1 - 0.8, y: Y0 - 0.3, w: 0.8, h: 0.25, fontSize: 9, color: C.accent3, align: "right" });

  text(s, "每一代做這四件事", { x: 5.1, y: 1.25, w: 4.3, h: 0.35, fontSize: 14, bold: true, color: C.accent1 });
  const steps = [
    ["生小孩：", "60 個方案兩兩配對，混合、突變，生出 60 個新方案"],
    ["分層：", "120 個放一起，沒被任何人比下去的是第 1 層；拿掉它們，剩下的再找第 2 層……"],
    ["留人：", "從第 1 層開始收，收滿 60 個。最後一層收不下時，留旁邊比較空的，讓方案分散"],
    ["重來：", "留下的 60 個進下一代"],
  ];
  steps.forEach(([head, body], i) => {
    const yy = 1.7 + i * 0.82;
    s.addText(String(i + 1), { shape: pres.shapes.OVAL, x: 5.1, y: yy, w: 0.36, h: 0.36, fill: { color: C.accent1 }, color: C.background1,
      fontSize: 12, bold: true, align: "center", valign: "middle", margin: 0, objectName: `step badge ${i + 1}` });
    text(s, [{ text: head, options: { bold: true } }, { text: body }], { x: 5.6, y: yy - 0.02, w: 3.85, h: 0.75, fontSize: 11.5 });
  });
  source(s, "NSGA-II：Deb 等人 2002 年提出的多目標演化演算法；「旁邊比較空」就是擁擠距離（crowding distance）");
  s.addNotes("（約 35 秒）NSGA-II 是一種多目標的演化演算法。重點是它不急著選出唯一的最好。看左邊這張示意圖，橫軸是花費、縱軸是勝率：B 比 A 貴、勝率又沒比較高，那 B 就被 A 比下去了。但 A 跟它右上角的方案，一個便宜、一個勝率高，誰都沒有全面贏誰，所以兩個都留著，這一整層就叫前緣。每一代就做四件事：先生出 60 個新方案，跟舊的混在一起分層，從第 1 層開始收到滿 60 個，收不下的那層就留旁邊比較空的，讓方案分散一點，然後進下一代。");
}

// ================================================================ 6. our setup (~25 s)
{
  const s = slide("方法", "我的設定：四個分數一起看，最後再挑");
  const objs = [["勝率", "越高越好"], ["平均贏一場要多久", "越短越好"], ["花多少錢", "越少越好"], ["打完剩多少兵", "越多越好"]];
  objs.forEach(([head, dir], i) => {
    const x = 0.6 + (i % 2) * 2.1, y = 1.3 + Math.floor(i / 2) * 0.8;
    box(s, [{ text: head, options: { bold: true, fontSize: 12, breakLine: true } }, { text: dir, options: { fontSize: 10, color: C.accent1 } }],
      x, y, 2.0, 0.68, { fill: { color: i === 1 ? C.background2 : C.background1 }, line: { color: C.accent1, width: i === 1 ? 2.25 : 1 }, objectName: `objective ${i + 1}` });
  });
  text(s, "平均贏一場要多久 ＝（贏的那幾場花的時間 ＋ 每輸一場算 48,000 幀）÷ 贏的場數", { x: 0.6, y: 2.95, w: 4.2, h: 0.55, fontSize: 11.5, bold: true });
  text(s, "常輸的方案這個數字會被拉得很大，所以又快又穩的才會排前面。最後就從前緣裡挑這個數字最小的。", { x: 0.6, y: 3.55, w: 4.2, h: 0.8, fontSize: 11.5, color: C.text2 });
  const hdr = (t) => ({ text: t, options: { bold: true, color: HEX.lt1, fill: { color: HEX.accent1 } } });
  const rows = [
    [hdr("參數"), hdr("設定")],
    ["族群／代數", `${SET.pop_size} 個方案，跑 ${SET.generations} 代`],
    ["挑爸媽", "隨機抽兩個，層數低（或旁邊比較空）的贏"],
    ["交配", `${Math.round(SET.crossover_rate * 100)}% 機率交配，每一格各從爸或媽拿`],
    ["突變", "某種兵 ±1、換成一樣貴的兵、或重設"],
    ["超過上限", "一律排在合格的後面（Deb 規則）"],
    ["起點", `以前的 ${fmt(SET.known_plans)} 個方案挑最好的 ${SET.top_k} 個`],
    ["評分", `每個方案跟 ${RUN.games.length} 場 AI 各打一次`],
    ["花多久", "12 核心跑約 8 小時"],
  ].map((r, i) => i === 0 ? r : r.map((c, j) => ({ text: c, options: { bold: j === 0, color: j === 0 ? HEX.dk2 : HEX.dk1 } })));
  s.addTable(rows, { x: 5.1, y: 1.3, w: 4.3, colW: [1.15, 3.15], fontSize: 11, fontFace: "Microsoft JhengHei",
    border: { type: "solid", color: "E5E7EB", pt: 0.75 }, rowH: 0.38, valign: "middle", margin: 0.05, objectName: "parameters" });
  source(s, "48,000 幀大約 38 分鐘，是以前輸的場次大概拖到的時間；參數：results/soviet_vs_hard_robust_20261213_131002.json");
  s.addNotes("（約 25 秒）套到我的問題，每個方案有四個分數：勝率、平均贏一場要多久、花多少錢、打完剩多少兵。第二個是我最在意的，輸一場直接算 48,000 幀，所以常輸的方案會被拉得很慢，又快又穩的才會排前面。四個分數不先加權，等前緣出來，我再挑這個最小的。右邊是參數：60 個方案跑 40 代，起點放了以前找過最好的 15 個，12 核心跑了大概 8 個小時。");
}

// ================================================================ 7. results (~25 s)
pres.addSection({ title: "結果" });
{
  const s = slide("結果", "跑出來的結果：第 13 代就找到了");
  const labels = GENS.map((g) => String(g.generation));
  s.addChart(pres.charts.LINE, [{ name: "贏一場（千幀）", labels, values: GENS.map((g) => +(g.best_frames_per_win / 1000).toFixed(1)) }], {
    x: 0.5, y: 1.2, w: 4.4, h: 3.4, chartColors: [HEX.accent1], lineSize: 2, lineDataSymbol: "none", showLegend: false,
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
    x: 5.0, y: 1.2, w: 4.5, h: 3.4, chartColors: [HEX.accent3, HEX.accent1, HEX.accent2], lineSize: 0,
    lineDataSymbol: "circle", lineDataSymbolSize: 7, showLegend: true, legendPos: "b",
    valAxisMinVal: 0, valAxisMaxVal: 160, catAxisMinVal: 0, catAxisMaxVal: 100,
    showValAxisTitle: true, valAxisTitle: "贏一場（千幀）", showCatAxisTitle: true, catAxisTitle: "勝率（%）",
    title: `最後的前緣 ${FRONT.length} 個方案：越右下越好`, ...AXIS, objectName: "pareto front",
  });
  const g0 = GENS[0], gb = GENS.find((g) => Math.round(g.best_frames_per_win) === Math.round(PICK.mean_frame));
  text(s, `第 0 代：贏一場 ${fmt(g0.best_frames_per_win)} 幀、勝率 ${pct(g0.its_win_rate)} → 第 ${gb.generation} 代：${fmt(gb.best_frames_per_win)} 幀、${pct(gb.its_win_rate)}`,
    { x: 0.6, y: 4.7, w: 8.8, h: 0.4, fontSize: 12, bold: true });
  source(s, `挑中的：天啟 ×${PICK.army.APOC}、防空履帶車 ×${PICK.army.HTK}、V3 ×${PICK.army.V3}…；右圖贏一場超過 160 千幀的畫在最上面`);
  s.addNotes(`（約 25 秒）左邊是每一代最快的方案：一開始贏一場要 4 萬 6 千幀，第 2 代就掉很多，第 ${gb.generation} 代到 3 萬 5 千，勝率也從 68% 爬到 88%。右邊是最後一代的前緣，越右下越好：藍點是我挑的，往左上是比較便宜、但比較常輸的方案。紅點是我自己原本手挑的，演算法找到的勝率更高，也更快。挑中的是天啟坦克 12 台加防空履帶車 10 台。`);
}

// ================================================================ 8. validation (~25 s)
{
  const s = slide("結果", "真的有用嗎？換對手考試，再上實機打");
  const plans = [["v22_pick", "NSGA-II 找的"], ["live_APOC10", "我原本手挑的"]];
  s.addChart(pres.charts.BAR, [
    { name: `找方案時用的 ${cmp("v22_pick", "train").games} 場`, labels: plans.map((p) => p[1]), values: plans.map(([k]) => Math.round(cmp(k, "train").win_rate * 100)) },
    { name: `藏起來的 ${cmp("v22_pick", "held").games} 場`, labels: plans.map((p) => p[1]), values: plans.map(([k]) => Math.round(cmp(k, "held").win_rate * 100)) },
  ], {
    x: 0.5, y: 1.2, w: 4.6, h: 3.9, barDir: "col", barGrouping: "clustered", chartColors: [HEX.accent3, HEX.accent1],
    showValue: true, dataLabelPosition: "outEnd", dataLabelFormatCode: '0"%"', valAxisMinVal: 0, valAxisMaxVal: 100,
    valAxisLabelFormatCode: '0"%"', showLegend: true, legendPos: "b", title: "模擬勝率", ...AXIS, objectName: "validation chart",
  });
  const dep = avg(LIVE.map((g) => g.depart)), win = avg(LIVE_WINS.map((g) => g.victory));
  text(s, "上實機：困難 AI 連打 10 場", { x: 5.5, y: 1.3, w: 3.9, h: 0.35, fontSize: 14, bold: true, color: C.accent1 });
  stat(s, 5.5, 1.75, 1.8, `${LIVE_WINS.length}／${LIVE.length}`, "全贏，沒輸也沒拖到逾時", C.accent5);
  stat(s, 7.5, 1.75, 1.9, `${mins(win)} 分`, "平均多久打贏", C.text1);
  stat(s, 5.5, 3.05, 1.8, fmt(dep), `平均第幾幀出門\n模擬猜 ${fmt(PICK.ready)}`, C.text1);
  text(s, `模擬器反而有點悲觀：藏起來的對局猜 ${pct(cmp("v22_pick", "held").win_rate)}，實機 10 場全贏`, { x: 7.5, y: 3.05, w: 1.9, h: 1.1, fontSize: 11, color: C.text2 });
  source(s, "藏起來的 38 場是後來才打的對局，找方案時完全沒用到；results/v22_compare_20261213.json、logs/series_v23_20261214.tsv");
  s.addNotes(`（約 25 秒）找到了，那它是不是只是剛好適合那 76 場？我拿藏起來的 38 場來考：NSGA-II 找的從 88% 掉到 74%，我原本手挑的從 78% 直接掉到 50%，所以演算法找的換了對手比較穩。最後真的上實機，對困難 AI 連打 10 場，10 場全贏，平均 ${mins(win)} 分鐘打完；出門的時間也跟模擬猜的差不多。來看其中一場。`);
}

// ================================================================ 9. video (~90 s)
{
  const s = slide("結果", "實機影片：從開局一路打到贏");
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

// ================================================================ 10. wrap-up (~10 s)
pres.addSection({ title: "總結" });
{
  const s = slide("總結", "總結");
  bullets(s, [
    ["先把模擬器弄準：", "用實機紀錄找出差最多的地方，一個一個補"],
    ["讓 NSGA-II 去找：", "不先決定勝率和速度誰重要，把取捨攤開再挑"],
    ["一路驗證到實機：", `找方案時 ${pct(PICK.win_rate)} → 藏起來的 ${pct(cmp("v22_pick", "held").win_rate)} → 實機 ${LIVE_WINS.length} 戰 ${LIVE_WINS.length} 勝`],
  ], { x: 0.6, y: 1.35, w: 5.2, h: 2.4, fontSize: 14 });
  text(s, "還沒做到的", { x: 6.2, y: 1.35, w: 3.2, h: 0.35, fontSize: 14, bold: true, color: C.accent2 });
  bullets(s, ["只試過一張地圖、一種對手", "方案開打前就固定，不會臨時改", "還沒跟隨機亂找比過"], { x: 6.2, y: 1.8, w: 3.2, h: 1.8, fontSize: 12.5 });
  text(s, "謝謝大家", { x: 0.6, y: 4.2, w: 8.8, h: 0.6, fontSize: 24, bold: true, color: C.text1, align: "center" });
  s.addNotes("（約 10 秒）總結一下：先把模擬器弄準，再讓 NSGA-II 把各種取捨攤開來挑，最後一路驗證到實機 10 戰 10 勝。還沒做到的是換地圖、換對手。謝謝大家。");
}

pres.writeFile({ fileName: OUT }).then(() => applyTheme(OUT, THEME)).then(() => console.log("wrote " + OUT));
