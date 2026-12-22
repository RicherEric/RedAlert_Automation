// 期末報告：資料驅動的多目標演化搜尋（NSGA-II），自動打贏紅色警戒 2 冷酷電腦。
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
const TOTAL_PLANS = SET.pop_size * RUN.generations.length;  // generation 0 plus 60 children in each of 40 generations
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
pres.title = "期末報告：用演化演算法自動打贏紅色警戒 2 冷酷電腦";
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

// 主線分兩部分：開打前「方案搜索」（① 評分 → ② 搜尋 → ③ 驗證）得到 x*，開打後「實際戰鬥」（蓋兵 → 集合 → 進攻）照 x* 打。
// 右上角兩格標出現在在哪一部分；每頁底下一句「→」接到下一頁。
const PARTS = ["一、方案搜索", "二、實際戰鬥"];
const PART_COLOR = [C.accent1, C.accent5];
const crumb = (s, k) => PARTS.forEach((t, i) => s.addText(t, {
  shape: pres.shapes.ROUNDED_RECTANGLE, rectRadius: 0.06, x: 7.3 + i * 1.08, y: 0.47, w: 1.02, h: 0.32, margin: 0,
  fill: { color: i === k ? PART_COLOR[k] : C.background1 }, line: { color: i === k ? PART_COLOR[k] : C.accent3, width: 0.75 },
  fontSize: 9.5, bold: i === k, color: i === k ? C.background1 : C.accent3, align: "center", valign: "middle", objectName: `part chip ${i + 1}`,
}));
const next = (s, t) => text(s, t, { x: 0.6, y: 4.78, w: 8.8, h: 0.32, fontSize: 12.5, bold: true, color: C.accent1 });

// 數學式：a_{13} 下標、x^{*} 上標，其他照字面
const eq = (str, o = {}) => str.split(/(_\{[^}]*\}|\^\{[^}]*\})/).filter(Boolean).map((p) =>
  p.startsWith("_{") ? { text: p.slice(2, -1), options: { ...o, subscript: true } }
    : p.startsWith("^{") ? { text: p.slice(2, -1), options: { ...o, superscript: true } }
      : { text: p, options: { ...o } });
// 多行：每行 [字串, 選項]，行尾自動斷行
const lines = (rows) => rows.flatMap(([str, o], i) => {
  const runs = eq(str, o);
  if (i < rows.length - 1) runs[runs.length - 1].options.breakLine = true;
  return runs;
});
const M = { fontFace: "Cambria Math" };

// ================================================================ 1. title (~10 s)
pres.addSection({ title: "問題" });
{
  const s = pres.addSlide({ masterName: "TITLE", sectionTitle: "問題" });
  s.addText("用演化演算法，\n讓我的 AI 打贏紅警 2 冷酷電腦", { placeholder: "title" });
  s.addText([
    { text: "期末報告", options: { breakLine: true, bold: true } },
    { text: "報告人：M1527488 柯義詮" },
  ], { placeholder: "body" });
  s.addImage({ path: IMG("Cncyr-cover.jpg"), x: 7.07, y: 1.3, w: 2.0, h: 2.52, altText: "紅色警戒 2：尤里的復仇 遊戲封面", objectName: "yr cover" });
  text(s, "紅色警戒 2：尤里的復仇", { x: 6.6, y: 3.9, w: 2.93, h: 0.3, fontSize: 10, color: C.accent3, align: "center" });
  text(s, "封面圖片來源：Wikipedia（合理使用）", { x: 6.6, y: 5.2, w: 2.93, h: 0.25, fontSize: 8, color: C.accent3, align: "center" });
  s.addNotes("（約 10 秒）大家好，我寫了一個 AI，去打紅警 2 裡最難的「冷酷」電腦。蓋什麼兵、蓋幾隻，是演算法自己找出來的。");
}

// ================================================================ 2. the problem as an optimisation problem → the three steps (~35 s)
{
  const s = slide("問題", "將出兵決策寫成一個最佳化問題");
  const units = [["APOC", "天啟坦克"], ["HTK", "防空履帶車"], ["HTNK", "犀牛坦克"], ["E2", "動員兵"], ["SHK", "特斯拉步兵"], ["BORIS", "Boris"]];
  units.forEach(([id, name], i) => {
    const x = 0.6 + i * 0.74, y = 1.2;
    // 圖示下緣印著遊戲內的舊譯名，裁掉只留圖
    s.addImage({ path: IMG(`units/${id}.png`), x, y, w: 0.66, h: 0.53, sizing: { type: "crop", x: 0, y: 0, w: 0.66, h: 0.41 }, altText: `${name}的遊戲圖示`, objectName: `cameo ${id}` });
    text(s, name, { x: x - 0.04, y: y + 0.43, w: 0.74, h: 0.22, fontSize: 8, color: C.text2, align: "center" });
  });
  text(s, "13 種兵，各蓋幾隻？\n→ 多目標整數規劃", { x: 5.3, y: 1.2, w: 4.1, h: 0.65, fontSize: 14, bold: true, color: C.accent1, valign: "middle" });
  // 上半：變數、目標、限制三欄
  const col = (label, formula, note, x, w) => {
    text(s, label, { x, y: 2.03, w, h: 0.26, fontSize: 11.5, bold: true, color: C.text2 });
    text(s, eq(formula, M), { x, y: 2.3, w, h: 0.32, fontSize: 12.5 });
    text(s, note, { x, y: 2.63, w, h: 0.26, fontSize: 10, color: C.text2 });
  };
  col("決策變數", "x = (a_{1}…a_{13}, e_{1}…e_{13}) ∈ ℤ^{26}", "a：各蓋幾隻　e：開局先多蓋什麼", 0.6, 2.55);
  col("目標函數", "max W(x)、min T(x)、min C(x)、max S(x)", "勝率、贏一場要多久、花費、剩下的兵", 3.2, 3.35);
  col("限制式", "a_{1} + … + a_{13} ≤ 40，e_{j} ≤ 8，蓋得完", "最多 40 隻，而且要蓋得完", 6.6, 2.8);
  // 下半：兩部分的總圖，x* 是接點
  const by = 3.52, bh = 0.95;
  const part = (title, x, w, items, bw, gap, color) => {
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y: 3.05, w, h: 1.62, rectRadius: 0.06, fill: { color: C.background2 }, line: { color: C.background2, width: 0.75 }, objectName: `panel ${title}` });
    text(s, title, { x: x + 0.12, y: 3.12, w: w - 0.24, h: 0.3, fontSize: 12.5, bold: true, color });
    let bx = x + 0.12;
    items.forEach(([h, d, o = {}], i) => {
      const w = o.w || bw;
      // o.dim：不是報告重點的步驟，灰框、字小一點
      box(s, two(h, d), bx, by, w, bh, { fontSize: o.size || 13, margin: 0.03, ...(o.dim ? { color: C.text2 } : {}),
        line: { color: o.dim ? C.accent3 : color, width: o.dim ? 0.75 : 1.25 }, objectName: `${title} ${i + 1}` });
      bx += w + gap;
      if (i < items.length - 1) arrow(s, bx - gap + 0.03, by + bh / 2, gap - 0.06, 0, { line: { color: C.text2, width: 1.5, endArrowType: "triangle", ...(color === C.accent1 && i === 0 ? { beginArrowType: "triangle" } : {}) } });
    });
  };
  part("一、方案搜索（開打前）", 0.5, 4.4, [["① 評分", "自製模擬器"], ["② 搜尋", "NSGA-II"], ["③ 驗證", "沒看過的對手"]], 1.18, 0.31, C.accent1);
  part("二、實際戰鬥（開打後）", 5.65, 3.85, [["蓋兵", "LightGBM", { w: 1.75, size: 15 }], ["集合、進攻", "規則＋戰術模擬", { w: 1.53, size: 12, dim: true }]], 1.05, 0.33, C.accent5);
  text(s, "方案 x*", { x: 4.88, y: by + 0.06, w: 0.79, h: 0.24, fontSize: 11, bold: true, color: C.accent1, align: "center" });
  arrow(s, 4.95, by + bh / 2, 0.65, 0, { line: { color: C.accent1, width: 2.25, endArrowType: "triangle" }, objectName: "plan to battle" });
  source(s, "圖示為遊戲內單位圖示（合理使用）");
  s.addNotes("（約 40 秒）要蓋什麼兵才打得贏？先把它寫成最佳化問題。變數是 13 種兵各蓋幾隻，和開局先多蓋什麼；目標是勝率高、贏得快、花費少、剩的兵多；限制是主力最多 40 隻。整個做法分兩部分。開打前是方案搜索：用模擬器評分，用 NSGA-II 搜尋，再用沒看過的對手驗證，得到最好的方案 x*。開打後是實際戰鬥：LightGBM 照 x* 蓋兵；集合和進攻是規則加上小型戰術模擬，不是這次的重點。");
}

// ================================================================ 3. ① scoring: the simulator I wrote (~25 s)
pres.addSection({ title: "方法" });
{
  const s = slide("方法", "① 評分：自製 Python 模擬器");
  crumb(s, 0);
  const steps = [
    ["經濟模擬", "兵什麼時候蓋齊？", C.accent1],
    ["出門、行軍", "什麼時候打到對方基地？", C.accent1],
    ["戰鬥模擬", "誰贏？剩多少兵？", C.accent1],
  ];
  const bw = 2.6, gap = 0.5;
  steps.forEach(([h, d, c], i) => {
    const x = 0.6 + i * (bw + gap);
    box(s, [{ text: h, options: { bold: true, breakLine: true } }, { text: d, options: { fontSize: 12.5, color: C.text2 } }], x, 1.3, bw, 0.95, { fontSize: 16, margin: 0.1, objectName: `sim step ${i + 1}` });
    if (i < 2) arrow(s, x + bw + 0.05, 1.775, gap - 0.1, 0);
  });
  box(s, "對手：76 場電腦錄影", 6.8, 2.6, 2.6, 0.5, { fontSize: 13, bold: true, line: { color: C.accent2, width: 1.25 }, objectName: "opponent" });
  arrow(s, 8.1, 2.28, 0, 0.3, { line: { color: C.accent2, width: 1.5, beginArrowType: "triangle" } });
  stat(s, 0.6, 2.36, 3.2, "25 分 → 2 秒", "算一場：實機 → 模擬器");
  // 一個方案怎麼變成四個目標值：76 場各模擬一次再平均
  text(s, "一個方案怎麼評分？", { x: 0.6, y: 3.3, w: 8.8, h: 0.3, fontSize: 13.5, bold: true, color: C.text1 });
  const flow = [
    ["方案 x", "", 1.15, C.accent1],
    ["76 場錄影", "各模擬一次", 1.65, C.accent2],
    ["76 個結果", "輸贏、時間、花費、剩兵", 2.3, C.accent3],
    ["取平均", "", 1.05, C.accent3],
    ["W、T、C、S", "四個目標值", 1.65, C.accent1],
  ];
  let fx = 0.6;
  flow.forEach(([h, d, w, color], i) => {
    box(s, d ? [{ text: h, options: { bold: true, breakLine: true } }, { text: d, options: { fontSize: 10.5, color: C.text2 } }] : h,
      fx, 3.64, w, 0.62, { fontSize: 14, bold: !d, line: { color, width: 1.25 }, objectName: `score flow ${i + 1}` });
    fx += w;
    if (i < flow.length - 1) arrow(s, fx + 0.03, 3.95, 0.19, 0);
    fx += 0.25;
  });
  text(s, "樣本平均近似：用 76 場代替所有可能的對手 → 挑出對各種對手都好的方案", { x: 0.6, y: 4.38, w: 8.8, h: 0.26, fontSize: 11, color: C.text2 });
  // 驗證 1：兵蓋齊的時間，模擬（挑中的方案）對實機 10 場的平均出門時間
  const depart = avg(LIVE.map((g) => g.depart));
  text(s, [
    { text: "驗證 1　", options: { color: C.accent5 } },
    { text: `兵蓋齊：模擬第 ${PICK.ready.toLocaleString("en-US")} 幀，實機平均第 ${Math.round(depart).toLocaleString("en-US")} 幀出門，只差約 ${Math.round(Math.abs(depart - PICK.ready) / depart * 100)}%`, options: { color: C.text1 } },
  ], { x: 0.6, y: 4.78, w: 8.8, h: 0.32, fontSize: 13, bold: true });
  s.addNotes("（約 35 秒）怎麼知道一個方案好不好？勝率沒有公式，打完才知道，實機一場要 25 分鐘，所以我自己寫模擬器，一場只要 2 秒。它先算兵什麼時候蓋齊，再算走過去要多久，最後把仗打完。每個方案都對 76 場錄影各模擬一次，再取平均，算出勝率、時間、花費、剩兵四個目標值。平均那麼多場，挑出來的方案才會對各種對手都好。對照實機，兵蓋齊的時間只差約 2%。");
}

// ================================================================ 4. ② search: what NSGA-II does (~35 s)
{
  const s = slide("方法", "② 搜尋：NSGA-II，目標互相衝突就先不選");
  crumb(s, 0);
  const X0 = 0.95, X1 = 4.3, Y0 = 1.55, Y1 = 3.95;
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
  text(s, "F₁ = 前緣", { x: px(0.08) + 0.1, y: py(0.92) - 0.05, w: 1.9, h: 0.25, fontSize: 10, bold: true, color: C.accent1 });
  text(s, "A", { x: px(0.25) - 0.4, y: py(0.48) - 0.12, w: 0.3, h: 0.25, fontSize: 11, bold: true, color: C.accent1, align: "right" });
  text(s, "B", { x: px(0.45) + 0.1, y: py(0.46) - 0.05, w: 0.3, h: 0.25, fontSize: 11, bold: true, color: C.text2 });
  text(s, [{ text: "● F₁　", options: { color: C.accent1 } }, { text: "● F₂　", options: { color: C.accent3 } }, { text: "○ F₃　", options: { color: C.accent3 } }, { text: "（示意圖）", options: { color: C.accent3 } }],
    { x: X0, y: Y1 + 0.36, w: 3.4, h: 0.25, fontSize: 9.5 });

  text(s, "A 支配 B：都不差、至少一個更好", { x: 5.0, y: 1.45, w: 4.4, h: 0.35, fontSize: 15, bold: true });
  text(s, eq("f_{k}(A) ≤ f_{k}(B) ∀k", M), { x: 5.0, y: 1.9, w: 4.4, h: 0.4, fontSize: 16, color: C.accent1 });
  text(s, "沒人支配的 = 前緣 F₁", { x: 5.0, y: 2.4, w: 4.4, h: 0.35, fontSize: 14, color: C.text2 });
  text(s, "每一代：", { x: 5.0, y: 3.15, w: 4.4, h: 0.35, fontSize: 15, bold: true });
  text(s, "60 個 → 再生 60 個 → 從前緣開始留 60 個", { x: 5.0, y: 3.55, w: 4.4, h: 0.35, fontSize: 14 });
  next(s, "→ 不用先決定哪個目標重要，跑完再挑");
  source(s, "Deb 等人 2002");
  s.addNotes("（約 35 秒）評分有了，方案那麼多，怎麼找？想贏就要多花錢，目標互相衝突。看左邊，A 比 B 便宜，勝率也不輸，就說 A 支配 B，B 被比下去。沒人比得下去的這一排，就是前緣。每一代 60 個方案再生 60 個，從前緣開始留，留滿 60 個。這樣不用先決定勝率和花費哪個重要，跑完再挑。");
}

// ================================================================ 5. ② search: my settings (~20 s)
{
  const s = slide("方法", "② 搜尋：套到我的問題");
  crumb(s, 0);
  text(s, "從前緣挑「平均贏一場最快」的", { x: 0.6, y: 1.5, w: 4.5, h: 0.35, fontSize: 15, bold: true, color: C.text1 });
  box(s, eq("T(x) = ( Σ 贏的時間 + 48,000 × 輸的場數 ) ⁄ 贏的場數", { ...M, bold: true }),
    0.6, 2.1, 4.5, 0.8, { fontSize: 13.5, color: C.accent1, fill: { color: C.background2 }, objectName: "pick rule" });
  text(s, "常輸的會被拉得很慢 → 又快又穩才勝出", { x: 0.6, y: 3.15, w: 4.5, h: 0.4, fontSize: 13, color: C.text2 });
  const hdr = (t) => ({ text: t, options: { bold: true, color: HEX.lt1, fill: { color: HEX.accent1 } } });
  const rows = [
    [hdr("參數"), hdr("設定")],
    ["族群／代數", `${SET.pop_size} 個，跑 ${SET.generations} 代`],
    ["第 0 代", "舊搜尋的前 15 名 ＋ 45 個隨機"],
    ["總共算了", `${fmt(TOTAL_PLANS)} 個 × ${RUN.games.length} 場 ≈ ${Math.round(TOTAL_PLANS * RUN.games.length / 1e3) / 10} 萬場`],
    ["花多久", "12 核心約 8 小時"],
  ].map((r, i) => i === 0 ? r : r.map((c, j) => ({ text: c, options: { bold: j === 0, color: j === 0 ? HEX.dk2 : HEX.dk1 } })));
  s.addTable(rows, { x: 5.4, y: 1.3, w: 4.0, colW: [1.25, 2.75], fontSize: 12, fontFace: "Microsoft JhengHei",
    border: { type: "solid", color: "E5E7EB", pt: 0.75 }, rowH: 0.56, valign: "middle", margin: 0.06, objectName: "parameters" });
  s.addNotes("（約 25 秒）前緣上有很多方案，挑哪一個？我挑平均贏一場最快的。輸一場要加 48,000 幀，所以常輸的會很慢，又快又穩的才會勝出。第 0 代有 15 個是以前搜尋結果的前 15 名，其他隨機。總共模擬大約 18.7 萬場，跑了 8 個小時。");
}

// ================================================================ 6. ② search: result (~20 s)
pres.addSection({ title: "結果" });
{
  const s = slide("結果", "② 搜尋的結果：第 13 代就收斂");
  crumb(s, 0);
  const labels = GENS.map((g) => String(g.generation));
  s.addChart(pres.charts.LINE, [{ name: "贏一場（千幀）", labels, values: GENS.map((g) => +(g.best_frames_per_win / 1000).toFixed(1)) }], {
    x: 0.5, y: 1.15, w: 4.4, h: 2.6, chartColors: [HEX.accent1], lineSize: 2, lineDataSymbol: "none", showLegend: false,
    valAxisMinVal: 30, valAxisMaxVal: 48, valAxisLabelFormatCode: "0", catAxisLabelFrequency: 5, showCatAxisTitle: true, catAxisTitle: "代",
    title: "每一代最好的 T(x)（千幀）", ...AXIS, objectName: "convergence frames",
  });
  const pts = FRONT.map((p, i) => ({ x: Math.round(p.win_rate * 100), y: +(Math.min(p.mean_frame, 160000) / 1000).toFixed(1), pick: i === RUN.chosen }));
  const base = { x: Math.round(BASE_TRAIN.win_rate * 100), y: +(BASE_TRAIN.per_win / 1000).toFixed(1) };
  s.addChart(pres.charts.SCATTER, [
    { name: "X", values: [...pts.map((p) => p.x), base.x] },
    { name: "前緣", values: [...pts.map((p) => (p.pick ? null : p.y)), null] },
    { name: "挑中的", values: [...pts.map((p) => (p.pick ? p.y : null)), null] },
    { name: "舊方案", values: [...pts.map(() => null), base.y] },
  ], {
    x: 5.0, y: 1.15, w: 4.5, h: 2.6, chartColors: [HEX.accent3, HEX.accent1, HEX.accent2], lineSize: 0,
    lineDataSymbol: "circle", lineDataSymbolSize: 7, showLegend: true, legendPos: "b",
    valAxisMinVal: 0, valAxisMaxVal: 160, catAxisMinVal: 0, catAxisMaxVal: 100,
    showValAxisTitle: true, valAxisTitle: "贏一場（千幀）", showCatAxisTitle: true, catAxisTitle: "勝率（%）",
    title: `第 40 代的 ${FRONT.length} 個方案：右＝常贏，下＝贏得快`, ...AXIS, objectName: "pareto front",
  });
  const g0 = GENS[0], gb = GENS.find((g) => Math.round(g.best_frames_per_win) === Math.round(PICK.mean_frame));
  next(s, `→ 模擬勝率 ${pct(g0.its_win_rate)} → ${pct(gb.its_win_rate)}。換成沒看過的對手，還行嗎？`);
  // 挑中的方案 x*：完整列出，照數量排
  const NAME = { APOC: "天啟坦克", HTK: "防空履帶車", V3: "V3 火箭車", HTNK: "犀牛坦克", E2: "動員兵", FLAKT: "防空步兵", BORIS: "Boris", SHK: "特斯拉步兵",
    HARV: "採礦車", SENGINEER: "工程師", NAINDP: "工業工廠" };
  const total = Object.values(PICK.army).reduce((a, b) => a + b, 0);
  const sorted = (o) => Object.entries(o).sort((a, b) => b[1] - a[1]);
  const army = sorted(PICK.army), early = sorted(PICK.early), all = [...army, ...early];
  const isArmy = (k) => k < army.length;
  s.addTable([
    [{ text: `挑中的 x*：主力共 ${total} 隻`, options: { colspan: army.length, bold: true, color: HEX.lt1, fill: { color: HEX.accent1 } } },
      { text: "開局先多蓋", options: { colspan: early.length, bold: true, color: HEX.lt1, fill: { color: HEX.dk2 } } }],
    all.map(([k]) => ({ text: NAME[k] || k, options: { fontSize: 10, color: HEX.dk2 } })),
    all.map(([, n], k) => ({ text: String(n), options: { fontSize: 14, bold: true, color: isArmy(k) ? HEX.accent1 : HEX.dk2 } })),
  ], { x: 0.6, y: 3.78, w: 8.8, colW: all.map(() => 8.8 / all.length), rowH: [0.27, 0.27, 0.33], fontSize: 11, fontFace: "Microsoft JhengHei",
    border: { type: "solid", color: "E5E7EB", pt: 0.75 }, align: "center", valign: "middle", margin: 0.02, objectName: "picked plan" });
  s.addNotes("（約 25 秒）結果找到什麼？左邊，第 13 代就收斂，勝率從 68% 升到 88%。右邊每個點是一個方案，越往右越常贏、越往下贏得越快；左上那些雖然常輸，但很便宜，所以也留在前緣上。藍點是挑中的，比紅點的舊方案更快、勝率更高。下面是完整方案，以天啟坦克和防空履帶車為主。");
}

// ================================================================ 7. ③ validation on held-out games (~15 s)
{
  const s = slide("結果", "③ 驗證：換成沒看過的對手");
  crumb(s, 0);
  const plans = [["v22_pick", "NSGA-II 找的"], ["live_APOC10", "舊方案"]];
  const rate = (k, split) => Math.round(cmp(k, split).win_rate * 100);
  s.addChart(pres.charts.BAR, [
    { name: `找方案時用的 ${cmp("v22_pick", "train").games} 場`, labels: plans.map((p) => p[1]), values: plans.map(([k]) => rate(k, "train")) },
    { name: `沒看過的 ${cmp("v22_pick", "held").games} 場`, labels: plans.map((p) => p[1]), values: plans.map(([k]) => rate(k, "held")) },
  ], {
    x: 0.5, y: 1.2, w: 5.1, h: 3.5, barDir: "col", barGrouping: "clustered", chartColors: [HEX.accent3, HEX.accent1],
    showValue: true, dataLabelPosition: "outEnd", dataLabelFormatCode: '0"%"', valAxisMinVal: 0, valAxisMaxVal: 100,
    valAxisLabelFormatCode: '0"%"', showLegend: true, legendPos: "b", title: "模擬勝率", ...AXIS, objectName: "validation chart",
  });
  const drop = (k) => `−${rate(k, "train") - rate(k, "held")}`;
  stat(s, 6.0, 1.5, 1.7, drop("v22_pick"), "百分點\nNSGA-II 找的", C.accent1);
  stat(s, 7.8, 1.5, 1.6, drop("live_APOC10"), "百分點\n舊方案", C.accent3);
  text(s, "換新對手都會變差（過度配適）", { x: 6.0, y: 3.1, w: 3.4, h: 0.35, fontSize: 13, color: C.text2 });
  text(s, "掉得少 = 比較穩", { x: 6.0, y: 3.55, w: 3.4, h: 0.4, fontSize: 17, bold: true, color: C.accent1 });
  next(s, "→ x* 決定了，怎麼照著打贏？");
  s.addNotes("（約 15 秒）換成沒看過的對手，還行嗎？拿另外 38 場來考，NSGA-II 找的掉到 74%，舊方案掉到 50%，所以演算法找的比較穩。方案 x* 就決定了。");
}

// ================================================================ 8. how the two algorithms fit together: NSGA-II writes the list, LightGBM builds it (~25 s)
pres.addSection({ title: "實戰" });
{
  const s = slide("實戰", "NSGA-II 開清單，LightGBM 照著蓋");
  crumb(s, 1);
  const G = C.accent5, total = Object.values(PICK.army).reduce((a, b) => a + b, 0);
  // 上排：前後關係，清單 x* 是接點
  const y = 1.22, h = 1.4;
  const algo = (name, when, what, x, color) => box(s, [
    { text: when, options: { fontSize: 11.5, color: C.text2, breakLine: true } },
    { text: name, options: { bold: true, fontSize: 19, color, breakLine: true } },
    { text: what, options: { bold: true, fontSize: 13 } },
  ], x, y, 2.7, h, { line: { color, width: 2 }, objectName: name });
  algo("NSGA-II", "開打前，跑一次", "決定：蓋什麼、各幾隻", 0.6, C.accent1);
  arrow(s, 3.35, y + h / 2, 0.4, 0, { objectName: "writes the list" });
  box(s, [
    { text: "清單 x*", options: { bold: true, fontSize: 14, breakLine: true } },
    { text: `天啟坦克 ${PICK.army.APOC}\n防空履帶車 ${PICK.army.HTK}\nV3 火箭車 ${PICK.army.V3}……共 ${total} 隻`, options: { fontSize: 12, color: C.text2 } },
  ], 3.8, y, 2.4, h, { fill: { color: C.background2 }, line: { color: C.accent3, width: 1 }, objectName: "list" });
  arrow(s, 6.25, y + h / 2, 0.4, 0, { objectName: "reads the list" });
  algo("LightGBM", "開打後，工廠一空就問", "決定：下一個先蓋哪個", 6.7, G);
  // 中排：LightGBM 每次怎麼選
  text(s, "每次怎麼選（一場約 180 次）", { x: 0.6, y: 2.82, w: 8.8, h: 0.28, fontSize: 12.5, bold: true, color: G });
  const steps = ["現在有什麼？", "清單還缺什麼？", "哪些現在能蓋？", "選分數最高的"], sw = 1.9, sg = 0.4;
  steps.forEach((t, i) => {
    const x = 0.6 + i * (sw + sg);
    box(s, t, x, 3.17, sw, 0.45, { fontSize: 12.5, bold: true, line: { color: G, width: 1 }, objectName: `pick step ${i + 1}` });
    if (i < 3) arrow(s, x + sw + 0.05, 3.395, sg - 0.1, 0);
  });
  next(s, "→ LightGBM 怎麼知道先蓋哪個？");
  s.addNotes("（約 25 秒）清單有了，怎麼變成部隊？NSGA-II 在開打前跑一次，開出清單 x*：蓋什麼、各幾隻。LightGBM 在開打後照清單蓋：每次工廠空了，就看現在有什麼、還缺什麼，選下一個先蓋哪個，一場大約選 180 次，直到蓋齊。");
}

// ================================================================ 9. LightGBM: what it is and how it was trained (~30 s)
// 數字：models/build/dagger.json 最後一輪（66,462 筆、模型 0.67 ms）
{
  const s = slide("實戰", "LightGBM：在模擬器裡學會先蓋哪個");
  crumb(s, 1);
  const G = C.accent5;
  // 左：是什麼（一棵小樹的示意）
  text(s, "像一連串的是非題", { x: 0.6, y: 1.2, w: 4.2, h: 0.32, fontSize: 15, bold: true, color: G });
  const ask = (t, x, y) => box(s, t, x, y, 1.45, 0.42, { fontSize: 12.5, bold: true, line: { color: G, width: 1.25 }, objectName: `ask ${t}` });
  const leaf = (t, x, y) => box(s, t, x, y, 1.25, 0.42, { fontSize: 12.5, fill: { color: C.background2 }, line: { color: C.accent3, width: 0.75 }, objectName: `leaf ${t}` });
  const branch = (x1, y1, x2, y2, t) => {
    s.addShape(pres.shapes.LINE, { x: Math.min(x1, x2), y: y1, w: Math.abs(x2 - x1), h: y2 - y1, flipH: x2 < x1, line: { color: C.text2, width: 1.25 } });
    text(s, t, { x: (x1 + x2) / 2 + (x2 < x1 ? -0.42 : 0.12), y: (y1 + y2) / 2 - 0.16, w: 0.3, h: 0.22, fontSize: 10.5, color: C.text2, align: "center" });
  };
  ask("缺電嗎？", 1.45, 1.7);
  branch(2.175, 2.12, 1.225, 2.5, "是"); branch(2.175, 2.12, 3.125, 2.5, "否");
  leaf("先蓋電廠", 0.6, 2.5); ask("缺前置建築？", 2.4, 2.5);
  branch(3.125, 2.92, 2.225, 3.3, "是"); branch(3.125, 2.92, 4.025, 3.3, "否");
  leaf("先補前置", 1.6, 3.3); leaf("蓋清單的兵", 3.4, 3.3);
  text(s, "（示意：其中一棵決策樹）", { x: 0.6, y: 3.84, w: 4.3, h: 0.26, fontSize: 11, color: C.text2 });
  // 右：怎麼學
  text(s, "在模擬器裡學", { x: 5.3, y: 1.2, w: 4.1, h: 0.32, fontSize: 15, bold: true, color: G });
  [["模擬器", "隨機出題，玩上千局", C.accent1], ["6.6 萬個例子", "這個局面 → 先蓋哪個", C.accent3], ["LightGBM", "不到 1 毫秒就選好", G]].forEach(([h, d, color], i) => {
    const y = 1.7 + i * 0.88;
    box(s, [{ text: h, options: { bold: true, fontSize: 15, breakLine: true } }, { text: d, options: { fontSize: 12, color: C.text2 } }], 5.3, y, 4.1, 0.62, { line: { color, width: 1.5 }, objectName: `learn ${i + 1}` });
    if (i < 2) arrow(s, 7.35, y + 0.64, 0, 0.21);
  });
  // 下：蓋齊之後＋成績
  const win = avg(LIVE_WINS.map((g) => g.victory));
  text(s, [
    { text: "蓋齊 → 集合 → 進攻　", options: { color: C.text1 } },
    { text: `${LIVE.length} 戰 ${LIVE_WINS.length} 勝，平均 ${mins(win)} 分鐘`, options: { color: G } },
  ], { x: 0.6, y: 4.5, w: 8.8, h: 0.42, fontSize: 17, bold: true });
  s.addNotes("（約 30 秒）LightGBM 怎麼知道先蓋哪個？它就像一連串的是非題：缺電嗎？先蓋電廠。缺前置建築嗎？先補。這些判斷是學來的：在模擬器裡隨機出題、玩了上千局，把每次該先蓋什麼記下來，一共 6.6 萬個例子。場上沒時間慢慢搜尋，它不到 1 毫秒就選好。蓋齊之後集合、進攻，連打 10 場全贏。來看其中一場。");
}

// ================================================================ 10. video (~90 s)
// 影片下緣留空：播放時 PowerPoint 的控制列會疊在影片正下方，下面不放字
{
  const s = slide("結果", "實機影片：蓋兵 → 集合 → 進攻");
  crumb(s, 1);
  text(s, "左上：遊戲畫面　右上：同一時間的全地圖（紅：我的 AI，藍：電腦）　下：雙方兵力", { x: 0.6, y: 1.13, w: 8.8, h: 0.26, fontSize: 10.5, color: C.text2, align: "center" });
  const video = V + "dash_hard_v22_music.mp4", cover = V + "dash_hard_v22_music_cover.png";
  const vh = 3.4, vw = vh * 16 / 9;
  if (fs.existsSync(video)) {
    s.addMedia({ type: "video", path: video, cover: fs.existsSync(cover) ? "data:image/png;base64," + fs.readFileSync(cover).toString("base64") : undefined,
      x: (10 - vw) / 2, y: 1.45, w: vw, h: vh, objectName: "live video" });
  } else {
    text(s, "（影片 thesis/videos/dash_hard_v22_music.mp4 還沒產生）", { x: 1.4, y: 2.8, w: 7.2, h: 0.5, align: "center", color: C.accent3 });
  }
  text(s, "配樂：Frank Klepacki\n〈Grinder〉紅警 2 原聲帶", { x: 0.4, y: 5.05, w: 1.55, h: 0.4, fontSize: 8, color: C.accent3 });
  s.addNotes("（約 90 秒，影片有配樂、自己會播，不用一直講）左上是遊戲畫面，右上是同一時間的全地圖，紅色是我的 AI、藍色是電腦，下面是雙方兵力。可以對照剛才的三步：前面是蓋兵，也派工程師去佔油井；兵到齊了就一起出門，先在電腦基地外面集合；最後衝進去。可以看下面電腦的建築數字一路往下掉，最後電腦被打敗。");
}

// ================================================================ 11. wrap-up (~15 s)
pres.addSection({ title: "總結" });
{
  const s = slide("總結", "總結：先找出方案，再照方案打贏");
  const rows = [
    ["一、方案搜索", "NSGA-II 找出清單：蓋什麼、各幾隻", `沒看過的對局，模擬勝率 ${pct(cmp("v22_pick", "held").win_rate)}（舊方案 ${pct(cmp("live_APOC10", "held").win_rate)}）`, C.accent1],
    ["二、實際戰鬥", "LightGBM 照清單蓋兵，再集合、進攻", `實機 ${LIVE.length} 戰 ${LIVE_WINS.length} 勝`, C.accent5],
  ];
  rows.forEach(([tag, q, r, color], i) => {
    const y = 1.35 + i * 1.3;
    s.addText(tag, { shape: pres.shapes.ROUNDED_RECTANGLE, rectRadius: 0.06, x: 0.6, y, w: 1.6, h: 1.0, fill: { color },
      color: C.background1, fontSize: 14, bold: true, align: "center", valign: "middle", margin: 0, objectName: `wrap tag ${i + 1}` });
    text(s, [{ text: q, options: { bold: true, fontSize: 15, breakLine: true } }, { text: r, options: { bold: true, color, fontSize: 16 } }],
      { x: 2.45, y, w: 6.95, h: 1.0, valign: "middle" });
  });
  text(s, [
    { text: "三層驗證　", options: { color: C.text1 } },
    { text: `模擬器：兵蓋齊只差約 2% → 沒看過的對手：${pct(cmp("v22_pick", "held").win_rate)} → 實機：${LIVE.length} 戰 ${LIVE_WINS.length} 勝`, options: { color: C.accent1 } },
  ], { x: 0.6, y: 3.78, w: 8.8, h: 0.35, fontSize: 13.5, bold: true });
  text(s, "目前只試過一張地圖、一種對手", { x: 0.6, y: 4.2, w: 8.8, h: 0.3, fontSize: 11.5, color: C.text2 });
  text(s, "謝謝大家", { x: 0.6, y: 4.62, w: 8.8, h: 0.55, fontSize: 24, bold: true, color: C.text1, align: "center" });
  s.addNotes("（約 20 秒）總結：開打前，NSGA-II 找出清單 x*；開打後，LightGBM 照清單蓋兵，再集合、進攻，實機 10 戰 10 勝。模擬器、沒看過的對手、實機，三層都驗證過。下一步是換地圖、換對手。謝謝大家。");
}

pres.writeFile({ fileName: OUT }).then(() => applyTheme(OUT, THEME)).then(() => console.log("wrote " + OUT));
