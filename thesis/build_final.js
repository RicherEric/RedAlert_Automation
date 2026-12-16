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

// 主線：第 2 頁拋出兩個問題（怎麼評分、怎麼找），之後依序 ① 評分 → ② 搜尋 → ③ 驗證，
// 右上角的三格標出講到哪一步；每頁底下一句「→」接到下一頁要回答的問題。
const STEPS = ["① 評分", "② 搜尋", "③ 驗證"];
const crumb = (s, k) => STEPS.forEach((t, i) => s.addText(t, {
  shape: pres.shapes.ROUNDED_RECTANGLE, rectRadius: 0.06, x: 7.3 + i * 0.72, y: 0.47, w: 0.66, h: 0.32, margin: 0,
  fill: { color: i === k ? C.accent1 : C.background1 }, line: { color: i === k ? C.accent1 : C.accent3, width: 0.75 },
  fontSize: 9.5, bold: i === k, color: i === k ? C.background1 : C.accent3, align: "center", valign: "middle", objectName: `step chip ${i + 1}`,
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
  s.addNotes("（約 10 秒）大家好，我這學期做的是：讓我寫的 AI 去打紅色警戒 2 遊戲內建、難度最高的「冷酷」電腦，而且要打贏。後面講「電腦」就是對手，「我的 AI」是我這邊。蓋什麼兵、蓋幾隻，不是我決定的，是演算法自己找出來的。");
}

// ================================================================ 2. the problem as an optimisation problem → two questions (~25 s)
{
  const s = slide("問題", "要決定的事：寫成一個最佳化問題");
  const units = [["APOC", "天啟坦克"], ["HTK", "防空履帶車"], ["HTNK", "犀牛坦克"], ["E2", "動員兵"], ["SHK", "特斯拉步兵"], ["BORIS", "Boris"]];
  units.forEach(([id, name], i) => {
    const x = 0.6 + i * 0.74, y = 1.22;
    // 圖示下緣印著遊戲內的舊譯名，裁掉只留圖
    s.addImage({ path: IMG(`units/${id}.png`), x, y, w: 0.66, h: 0.53, sizing: { type: "crop", x: 0, y: 0, w: 0.66, h: 0.41 }, altText: `${name}的遊戲圖示`, objectName: `cameo ${id}` });
    text(s, name, { x: x - 0.04, y: y + 0.43, w: 0.74, h: 0.22, fontSize: 8, color: C.text2, align: "center" });
  });
  const row = (label, body, y, o = {}) => {
    text(s, label, { x: 0.6, y, w: 1.05, h: 0.32, fontSize: 11.5, bold: true, color: C.text2 });
    text(s, body, { x: 1.65, y, w: 3.55, h: 0.32, fontSize: 13, ...o });
  };
  row("決策變數", eq("x = (a_{1}…a_{13}, e_{1}…e_{13}) ∈ ℤ^{26}", M), 2.0, { color: C.accent1 });
  text(s, "a：13 種兵各蓋幾隻　e：開局先多蓋什麼", { x: 1.65, y: 2.33, w: 3.55, h: 0.26, fontSize: 10, color: C.text2 });
  row("目標函數", eq("max W(x)、min T(x)、min C(x)、max S(x)", M), 2.7);
  text(s, "勝率、贏一場要多久、花費、剩下的兵", { x: 1.65, y: 3.03, w: 3.55, h: 0.26, fontSize: 10, color: C.text2 });
  row("限制式", eq("a_{1} + … + a_{13} ≤ 40，e_{j} ≤ 8，要蓋得完", M), 3.4);
  text(s, "40：主力總數上限　8：開局每種上限（我設的範圍）", { x: 1.65, y: 3.73, w: 3.7, h: 0.26, fontSize: 10, color: C.text2 });
  text(s, "→ 多目標整數規劃", { x: 0.6, y: 4.1, w: 4.6, h: 0.35, fontSize: 14, bold: true, color: C.accent1 });
  const qs = [
    ["① 目標函數沒有公式", "W、T 要打完才知道，實機一場 25 分鐘（黑箱）", "→ 自己寫模擬器來算目標值"],
    ["② 整數、不可微、目標互相衝突", "不能用梯度法，也沒有單一最佳解", "→ 演化演算法 NSGA-II 找 Pareto 前緣"],
  ];
  qs.forEach(([q, why, ans], i) => box(s, [
    { text: q, options: { bold: true, fontSize: 13.5, breakLine: true } },
    { text: why, options: { fontSize: 11, color: C.text2, breakLine: true } },
    { text: ans, options: { fontSize: 12, bold: true, color: C.accent1 } },
  ], 5.45, 1.3 + i * 1.5, 3.95, 1.25, { align: "left", margin: 0.14, objectName: `question ${i + 1}` }));
  next(s, "最後 ③ 驗證：找到的解換到沒看過的對手、上實機，還是好的嗎？");
  source(s, "圖示為遊戲內單位圖示（合理使用），候選共 13 種；蓋的先後順序交給另一個訓練好的模型，不在這次的決策變數裡");
  s.addNotes("（約 25 秒）先把問題寫成最佳化的形式。決策變數是 26 個整數：13 種兵各蓋幾隻，加上開局先多蓋什麼。目標函數有四個：勝率越高越好、贏一場的時間越短越好、花費越少越好、剩下的兵越多越好。限制式是主力最多 40 隻、開局每種最多先多蓋 8 個，這是我設的搜尋範圍，另外要蓋得完，也就是錢和前置建築要夠。所以這是一個多目標整數規劃。難在兩點：第一，目標函數沒有公式，要打完才知道，實機一場要 25 分鐘，所以我自己寫模擬器來算目標值。第二，變數是整數、函數不可微、目標又互相衝突，不能用梯度法，也沒有單一最佳解，所以用演化演算法 NSGA-II 找 Pareto 前緣。最後再驗證。");
}

// ================================================================ 3. system: how data flows from training to the live game (~25 s)
{
  const s = slide("問題", "程式怎麼控制紅警 2：資料怎麼流");
  const lab = (t, y) => text(s, t, { x: 0.6, y, w: 8.8, h: 0.26, fontSize: 11, bold: true, color: C.text2 });
  const tag = (t, x, y, w, color = C.accent1) => text(s, t, { x, y, w, h: 0.4, fontSize: 9, color, align: "center", valign: "top" });
  // 上排：離線（全部 Python）
  lab("離線訓練：不用開遊戲，全部 Python", 1.15);
  const ty = 1.45, th = 0.75, tw = 1.45, tx = [0.6, 3.05, 5.5, 7.95];
  [["遊戲規則檔", "rulesmd.ini"], ["模擬器", "經濟＋戰鬥"], ["NSGA-II", "60 個 × 40 代"], ["方案 x*", "蓋什麼、各幾隻"]].forEach(([h, d], i) => {
    box(s, two(h, d), tx[i], ty, tw, th, { fontSize: 12.5, objectName: `offline ${i + 1}`,
      ...(i === 3 ? { fill: { color: C.background2 }, line: { color: C.accent1, width: 2 } } : {}) });
  });
  arrow(s, 2.1, ty + 0.25, 0.9, 0);
  tag("每種兵的價格、\n血量、射程", 2.05, ty + 0.32, 1.0);
  arrow(s, 4.55, ty + 0.25, 0.9, 0, { line: { color: C.text2, width: 1.5, beginArrowType: "triangle", endArrowType: "triangle" } });
  tag("x 進去、\n四個分數出來", 4.5, ty + 0.32, 1.0);
  arrow(s, 7.0, ty + 0.25, 0.9, 0);
  tag("存成 JSON", 6.95, ty + 0.32, 1.0);

  // 下排：實機
  lab("實機：Python ⇄ C++ ⇄ 遊戲", 2.55);
  const gy = 2.85, gh = 0.85;
  box(s, two("紅警 2 遊戲", "gamemd.exe"), 0.6, gy, 1.9, gh, { fontSize: 12.5, line: { color: C.text2, width: 1.25 }, objectName: "game" });
  box(s, two("ra2bridge.dll（C++）", "注入遊戲，每一幀執行"), 3.6, gy, 2.3, gh, { fontSize: 12.5, objectName: "bridge" });
  box(s, two("execute.py（Python）", "照方案蓋兵、派兵、集火"), 7.4, gy, 2.0, gh, { fontSize: 12, objectName: "executor" });
  arrow(s, 8.65, ty + th + 0.04, 0, gy - ty - th - 0.08);
  tag("讀方案 JSON", 8.7, 2.3, 0.8);
  arrow(s, 2.55, gy + 0.25, 1.0, 0, { line: { color: C.text2, width: 1.5, beginArrowType: "triangle" } });
  tag("轉成遊戲事件\n像玩家點滑鼠", 2.5, gy + 0.32, 1.1);
  arrow(s, 5.95, gy + 0.25, 1.4, 0, { line: { color: C.text2, width: 1.5, beginArrowType: "triangle" } });
  tag("一行文字指令\n「PRODUCE HTNK」\n本機 TCP", 5.9, gy + 0.32, 1.5);
  // 讀的那條：遊戲記憶體 → Python
  const ly = gy + gh + 0.25, G = C.accent5;
  s.addShape(pres.shapes.LINE, { x: 1.55, y: gy + gh, w: 0, h: 0.25, line: { color: G, width: 1.5 } });
  s.addShape(pres.shapes.LINE, { x: 1.55, y: ly, w: 6.85, h: 0, line: { color: G, width: 1.5 } });
  s.addShape(pres.shapes.LINE, { x: 8.4, y: gy + gh, w: 0, h: 0.25, line: { color: G, width: 1.5, beginArrowType: "triangle" } });
  text(s, "Python 直接讀遊戲記憶體（只讀不寫）：每秒一筆全場的兵、位置、血量、錢 → 存成 JSONL 紀錄", { x: 1.8, y: ly + 0.04, w: 6.5, h: 0.26, fontSize: 10, color: G, align: "center" });
  text(s, "→ 紀錄累積成：110 場校正模擬器 → 其中 76 場當搜尋的對手；之後再打的 38 場做驗證", { x: 0.6, y: 4.78, w: 8.8, h: 0.3, fontSize: 12.5, bold: true, color: C.accent1 });
  source(s, "指令只走本機，網路對戰模式下 DLL 拒絕執行；開遊戲、進遭遇戰也由 Python 自動點選單");
  s.addNotes("（約 20 秒）先講資料怎麼流。上排是離線，全部 Python：從遊戲的規則檔解出每種兵的數值做成模擬器；NSGA-II 每丟一個方案 x 進模擬器，就拿回四個分數，最後的方案存成 JSON。下排是實機：Python 讀這個 JSON，用一行一行的文字指令透過本機連線傳給我用 C++ 寫的 DLL，DLL 在遊戲裡把它變成遊戲事件。另一邊 Python 每秒讀一次遊戲記憶體存成紀錄，這些紀錄後面會用三次：到 11 月 12 日累積的 110 場對冷酷電腦的紀錄拿來校正模擬器，其中 11 月 11 日以前、打得夠長的 76 場當搜尋時的對手，之後再打的 38 場留著做驗證。");
}

// ================================================================ 4. system: the live control loop (~25 s)
{
  const s = slide("問題", "實機時：每 0.1 秒「讀 → 想 → 做」一次");
  const y0 = 1.35, h0 = 2.5;
  box(s, [
    { text: "① 讀", options: { bold: true, fontSize: 15, color: C.accent5, breakLine: true } },
    { text: "Python 讀遊戲記憶體\n（只讀不寫）\n\n得到一張快照：\n每個單位的種類、\n位置、血量，\n錢、工廠進度", options: { fontSize: 11.5, color: C.text2 } },
  ], 0.6, y0, 2.0, h0, { valign: "top", margin: 0.12, line: { color: C.accent5, width: 1.5 }, objectName: "read" });
  arrow(s, 2.65, y0 + h0 / 2, 0.35, 0);
  box(s, [
    { text: "② 想（Python）", options: { bold: true, fontSize: 15, color: C.accent1, breakLine: true } },
    { text: " ", options: { fontSize: 6, breakLine: true } },
    { text: "蓋什麼：", options: { bold: true, fontSize: 12 } },
    { text: "工廠一空，問建造模型下一個蓋什麼，蓋到 x* 的數量", options: { fontSize: 11.5, color: C.text2, breakLine: true } },
    { text: "　→ LightGBM", options: { fontSize: 10.5, bold: true, color: C.accent1, breakLine: true } },
    { text: " ", options: { fontSize: 6, breakLine: true } },
    { text: "顧基地：", options: { bold: true, fontSize: 12 } },
    { text: "修建築、工程師佔油井、礦車找礦", options: { fontSize: 11.5, color: C.text2, breakLine: true } },
    { text: "　→ 手寫規則", options: { fontSize: 10.5, bold: true, color: C.text2, breakLine: true } },
    { text: " ", options: { fontSize: 6, breakLine: true } },
    { text: "打仗：", options: { bold: true, fontSize: 12 } },
    { text: "每 30 秒把局面丟進模擬器，試先拆哪一群建築最好", options: { fontSize: 11.5, color: C.text2, breakLine: true } },
    { text: "　→ 模擬器＋電腦走位的 LightGBM；每隻兵打誰：規則", options: { fontSize: 10.5, bold: true, color: C.accent1 } },
  ], 3.05, y0, 3.75, h0, { align: "left", valign: "top", margin: 0.14, objectName: "think" });
  arrow(s, 6.85, y0 + h0 / 2, 0.35, 0);
  box(s, [
    { text: "③ 做", options: { bold: true, fontSize: 15, color: C.accent2, breakLine: true } },
    { text: "Python 送一行文字\n「ATTACK 兵 目標」\n\n↓ 本機 TCP\n\nC++ DLL 在遊戲裡\n轉成遊戲事件，\n像玩家點滑鼠", options: { fontSize: 11.5, color: C.text2 } },
  ], 7.25, y0, 2.15, h0, { valign: "top", margin: 0.12, line: { color: C.accent2, width: 1.5 }, objectName: "act" });
  // 回到 ① 的迴圈箭頭
  const ly = y0 + h0 + 0.22;
  s.addShape(pres.shapes.LINE, { x: 8.3, y: y0 + h0, w: 0, h: 0.22, line: { color: C.text2, width: 1.25 } });
  s.addShape(pres.shapes.LINE, { x: 1.6, y: ly, w: 6.7, h: 0, line: { color: C.text2, width: 1.25 } });
  s.addShape(pres.shapes.LINE, { x: 1.6, y: y0 + h0, w: 0, h: 0.22, line: { color: C.text2, width: 1.25, beginArrowType: "triangle" } });
  text(s, "遊戲變了 → 下一輪再讀", { x: 3.5, y: ly + 0.04, w: 3.0, h: 0.26, fontSize: 10.5, color: C.text2, align: "center" });
  next(s, "→ 演算法只決定「蓋什麼、各幾隻」；實機上誰先蓋、打誰，是這個迴圈當場決定");
  source(s, "建造模型是另一個 LightGBM，模仿基因演算法老師學出來；何時出門、集合也是規則（兵到齊才走）");
  s.addNotes("（約 25 秒）實機的時候，Python 每 0.1 秒跑一輪：先讀，從遊戲記憶體拿到一張快照，每個單位在哪、血量多少、錢和工廠進度。再想：工廠空了，就問建造模型下一個蓋什麼，這是 LightGBM；顧基地，像修建築、派工程師佔油井，是手寫規則；兵到齊才出門，打仗時每 30 秒把當下局面丟進模擬器，裡面用前面學的 電腦走位模型，試先拆哪一群建築最好，每隻兵打誰則是規則。最後做：送一行文字指令給 C++ 的 DLL，在遊戲裡變成跟玩家點滑鼠一樣的事件。遊戲變了，下一輪再讀。");
}

// ================================================================ 5. ① scoring: the simulator I wrote (~25 s)
pres.addSection({ title: "方法" });
{
  const s = slide("方法", "① 評分：自己用 Python 寫的模擬器");
  crumb(s, 0);
  text(s, "一個方案 x 對上一場錄下來的電腦，模擬器這樣算：", { x: 0.6, y: 1.2, w: 8.8, h: 0.3, fontSize: 13, bold: true });
  const steps = [
    ["經濟模擬", "照規則檔的價格、建造時間、電力、礦車採礦，算兵什麼時候蓋齊", C.accent1],
    ["出門、行軍", "蓋齊就出門；路程 ÷ 最慢的兵速度 = 抵達時間", C.accent1],
    ["戰鬥模擬", "照遊戲的傷害、裝甲、射程、射速，每 5 幀算一次", C.accent1],
  ];
  const bw = 2.6, gap = 0.5;
  steps.forEach(([h, d, c], i) => {
    const x = 0.6 + i * (bw + gap);
    box(s, two(h, d), x, 1.65, bw, 1.15, { fontSize: 13.5, margin: 0.1, objectName: `sim step ${i + 1}` });
    if (i < 2) arrow(s, x + bw + 0.05, 2.22, gap - 0.1, 0);
  });
  box(s, two("對手：電腦的真實錄影", "電腦在那一刻有哪些兵、建築；之後會補兵、放閃電風暴"), 6.8, 3.05, 2.6, 1.0,
    { fontSize: 12.5, margin: 0.1, line: { color: C.accent2, width: 1.25 }, objectName: "opponent" });
  arrow(s, 8.1, 2.83, 0, 0.2, { line: { color: C.accent2, width: 1.5, beginArrowType: "triangle" } });
  text(s, lines([
    ["結果：贏／輸、第幾幀贏、花多少錢、剩多少兵", { bold: true, fontSize: 13 }],
    ["一個方案對 76 場各算一次，取平均當目標值", { fontSize: 12.5, color: C.text2 }],
    ["= 樣本平均近似：要對各種對手都好（穩健），不是只贏一場", { fontSize: 12, bold: true, color: C.accent1 }],
    ["算一場約 2 秒；實機一場要 25 分鐘", { fontSize: 12.5, color: C.text2 }],
  ]), { x: 0.6, y: 3.05, w: 6.0, h: 1.55, paraSpaceAfter: 5 });
  next(s, "→ 但自己寫的模擬器準不準？拿 110 場實機紀錄對答案");
  source(s, "ra2tools/economy.py、combat.py；沒做的：地形、尋路、單位互相卡位、升級");
  s.addNotes("（約 25 秒）第一步是評分，所以我自己用 Python 寫了一個模擬器。給它一個方案 x 和一場錄下來的電腦對局，它先做經濟模擬：照遊戲規則檔的價格、建造時間、電力和礦車採礦，算出兵什麼時候蓋齊；蓋齊就出門，用路程和最慢的兵算抵達時間；到了就做戰鬥模擬，照遊戲的傷害、裝甲、射程、射速，每 5 幀算一次，對手是 電腦在那一刻真實的部隊和整個基地。結果就是輸贏、第幾幀贏、花多少、剩多少。一個方案對 76 場各算一次取平均，這在最佳化裡叫樣本平均近似，目的是找對各種對手都好的穩健解，而不是剛好贏某一場的解。");
}

// ================================================================ 6. ① scoring: checking it against the live logs (~25 s)
{
  const s = slide("方法", "① 評分：拿實機紀錄對答案");
  crumb(s, 0);
  s.addChart(pres.charts.BAR, [{ name: "我方損失 R²", labels: ["第一版", "＋風暴", "＋戰機彈藥", "＋駐軍等"], values: [0.09, 0.15, 0.27, 0.48] }], {
    x: 0.5, y: 1.2, w: 4.5, h: 2.9, barDir: "col", chartColors: [HEX.accent1], showValue: true, dataLabelPosition: "outEnd",
    dataLabelFormatCode: "0.00", valAxisMinVal: 0, valAxisMaxVal: 0.6, valAxisLabelFormatCode: "0.0", showLegend: false, catAxisLabelRotate: 0,
    title: "戰鬥：跑 30 秒猜我方損失（R²）", ...AXIS, objectName: "calibration chart",
  });
  s.addChart(pres.charts.BAR, [{ name: "R²", labels: ["規則：衝向最近的我方", "規則：照剛剛的速度走", "LightGBM"], values: [-3.1, 0.48, 0.80] }], {
    x: 5.1, y: 1.2, w: 4.4, h: 2.9, barDir: "bar", chartColors: [HEX.accent1], invertedColors: [HEX.accent2],
    showValue: true, dataLabelPosition: "outEnd", dataLabelFormatCode: "0.00", valAxisMinVal: -5, valAxisMaxVal: 1.5, valAxisMajorUnit: 1,
    valAxisLabelFormatCode: "0", catAxisLabelPos: "low", showLegend: false, title: "電腦的兵 5 秒後在哪（R²）", ...AXIS, objectName: "ai move chart",
  });
  text(s, "看差最多的幾段，補上漏掉的（例：閃電風暴）", { x: 0.6, y: 4.2, w: 4.4, h: 0.5, fontSize: 11.5, color: C.text2 });
  text(s, "規則比假設不動還差 → 改用 LightGBM 學\n（用在實機的戰術模擬）", { x: 5.2, y: 4.2, w: 4.2, h: 0.5, fontSize: 11.5, color: C.text2 });
  next(s, `→ 有了評分，每個方案跟其中 ${RUN.games.length} 場電腦的真實對局 各算一次（之後的 38 場先藏起來）`);
  source(s, "R² = 1 − Σ(實際−猜的)² ⁄ Σ(實際−平均)²，1 是完全猜中；都用沒參與校正的場次算；LightGBM 輸入 18 個特徵，答案是紀錄裡 5 秒後的位置");
  s.addNotes(`（約 25 秒）自己寫的模擬器準不準？拿 110 場對冷酷電腦的實機紀錄對答案，按整場切開，用沒參與校正的場次算分數。左邊：從實機某一刻開始讓戰鬥模擬跑 30 秒，猜我方損失多少，一開始 R² 只有 0.09。我去看差最多的那幾段，例如 電腦的閃電風暴在轟我基地，模擬器沒做，就補上，一個一個補到 0.48。右邊：電腦的兵怎麼走，我寫的規則「衝向最近的我方」是負 3.1，比假設它不動還差，所以改用 LightGBM 從紀錄學，到 0.80，這個用在實機每 30 秒的戰術模擬。有了評分，每個方案就跟其中 ${RUN.games.length} 場電腦的真實對局 各算一次，之後再打的 38 場先藏起來。`);
}

// ================================================================ 5. ② search: what NSGA-II does (~30 s)
{
  const s = slide("方法", "② 搜尋：NSGA-II，目標互相衝突就先不選");
  crumb(s, 1);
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

  text(s, "A 支配 B：每個目標都不差、至少一個更好", { x: 5.0, y: 1.35, w: 4.4, h: 0.3, fontSize: 13, bold: true });
  text(s, eq("f_{k}(A) ≤ f_{k}(B) ∀k", M), { x: 5.0, y: 1.7, w: 4.4, h: 0.4, fontSize: 16, color: C.accent1 });
  text(s, "沒被任何人支配的 = 前緣 F₁", { x: 5.0, y: 2.15, w: 4.4, h: 0.3, fontSize: 12, color: C.text2 });
  text(s, "每一代：", { x: 5.0, y: 2.75, w: 4.4, h: 0.3, fontSize: 13, bold: true });
  text(s, lines([
    ["60 個 → 交配、突變 → 再生 60 個", { fontSize: 12.5 }],
    ["120 個分層 F₁, F₂ …，從 F₁ 開始留滿 60 個", { fontSize: 12.5 }],
    ["同一層留不下：留旁邊比較空的（保持多樣性）", { fontSize: 12.5 }],
  ]), { x: 5.0, y: 3.1, w: 4.4, h: 1.05, paraSpaceAfter: 6 });
  text(s, "為什麼不加權成一個目標？權重要先猜，而且前緣凹進去的解，加權和怎麼調都找不到", { x: 5.0, y: 4.15, w: 4.4, h: 0.55, fontSize: 11, color: C.accent2 });
  next(s, "→ 不用事先決定「勝率和花費哪個重要」，跑完再從前緣裡挑");
  source(s, "Deb 等人 2002；「旁邊比較空」是擁擠距離 dᵢ = Σₖ (右鄰 − 左鄰) ⁄ (最大 − 最小)；目標都寫成越小越好");
  s.addNotes("（約 30 秒）第二步是找。目標互相衝突：想贏就要多花錢。NSGA-II 的核心是「支配」：A 每個目標都不比 B 差、至少一個更好，就說 A 支配 B。看左邊，A 比 B 便宜、勝率又不低，所以 B 被比下去。沒被任何人支配的那一排叫前緣 F1。每一代：60 個方案交配、突變，再生 60 個；新舊 120 個一起分層，從 F1 開始留，所以好的解不會被丟掉；同一層留不下時，留旁邊比較空的，保持多樣性，避免太早收斂。為什麼不把目標加權成一個？權重要先猜，而且前緣凹進去的那些解，加權和怎麼調都找不到。所以不用事先決定誰重要，跑完再挑。");
}

// ================================================================ 6. ② search: my settings (~25 s)
{
  const s = slide("方法", "② 搜尋：套到我的問題");
  crumb(s, 1);
  text(s, "四個目標：勝率、贏一場要多久、花費、剩下的兵", { x: 0.6, y: 1.3, w: 4.5, h: 0.3, fontSize: 13, bold: true });
  text(s, "最後挑「平均贏一場最快」的：", { x: 0.6, y: 1.9, w: 4.5, h: 0.3, fontSize: 13, color: C.text2 });
  box(s, eq("T(x) = ( Σ 贏的時間 + 48,000 × 輸的場數 ) ⁄ 贏的場數", { ...M, bold: true }),
    0.6, 2.3, 4.5, 0.7, { fontSize: 13.5, color: C.accent1, fill: { color: C.background2 }, objectName: "pick rule" });
  text(s, "輸一場算 48,000 幀（約 38 分鐘），常輸的會被拉得很慢，\n又快又穩的才會勝出", { x: 0.6, y: 3.15, w: 4.5, h: 0.7, fontSize: 12, color: C.text2 });
  text(s, "先最佳化、後決策：整條前緣算出來，看完取捨才挑", { x: 0.6, y: 3.95, w: 4.5, h: 0.5, fontSize: 12, bold: true, color: C.accent1 });
  const hdr = (t) => ({ text: t, options: { bold: true, color: HEX.lt1, fill: { color: HEX.accent1 } } });
  const rows = [
    [hdr("參數"), hdr("設定")],
    ["族群／代數", `${SET.pop_size} 個，跑 ${SET.generations} 代`],
    ["第 0 代", `最好 ${SET.top_k} 個＋隨機 ${SET.pop_size - SET.top_k} 個`],
    ["交配／突變", `${Math.round(SET.crossover_rate * 100)}%／某種兵 ±1 等`],
    ["總共算了", `${fmt(TOTAL_PLANS)} 個 × ${RUN.games.length} 場 ≈ ${Math.round(TOTAL_PLANS * RUN.games.length / 1e3) / 10} 萬場`],
    ["花多久", "12 核心約 8 小時"],
  ].map((r, i) => i === 0 ? r : r.map((c, j) => ({ text: c, options: { bold: j === 0, color: j === 0 ? HEX.dk2 : HEX.dk1 } })));
  s.addTable(rows, { x: 5.4, y: 1.3, w: 4.0, colW: [1.25, 2.75], fontSize: 12, fontFace: "Microsoft JhengHei",
    border: { type: "solid", color: "E5E7EB", pt: 0.75 }, rowH: 0.5, valign: "middle", margin: 0.06, objectName: "parameters" });
  next(s, "→ 跑完 40 代，找到什麼？");
  source(s, `限制：兵最多 40 隻、要蓋得完（不合格的排後面，Deb 的可行性規則）；暖啟動：從 ${fmt(SET.known_plans)} 個已知方案（以前搜尋的前緣）挑最好 ${SET.top_k} 個`);
  s.addNotes("（約 25 秒）套到我的問題：每個方案有四個目標：勝率、平均贏一場要多久、花多少錢、打完剩多少兵。這是「先最佳化、後決策」：整條前緣都算出來，看完取捨，我才挑 T 最小的，也就是平均贏一場最快的。T 是把贏的場次時間加起來，輸一場算 48,000 幀，再除以贏的場數，所以常輸的方案會被拉得很慢。右邊是參數：以前每次搜尋留下的前緣共 1,299 個方案，先評分挑最好的 15 個，再加 45 個隨機，湊成第 0 代 60 個，這叫暖啟動。之後每代生 60 個新的，跑 40 代，總共算了 2,460 個方案，每個對 76 場，大約 18.7 萬場模擬，12 核心跑 8 個小時。");
}

// ================================================================ 7. ② search: result (~20 s)
pres.addSection({ title: "結果" });
{
  const s = slide("結果", "② 搜尋的結果：第 13 代就收斂");
  crumb(s, 1);
  const labels = GENS.map((g) => String(g.generation));
  s.addChart(pres.charts.LINE, [{ name: "贏一場（千幀）", labels, values: GENS.map((g) => +(g.best_frames_per_win / 1000).toFixed(1)) }], {
    x: 0.5, y: 1.15, w: 4.4, h: 2.6, chartColors: [HEX.accent1], lineSize: 2, lineDataSymbol: "none", showLegend: false,
    valAxisMinVal: 30, valAxisMaxVal: 48, valAxisLabelFormatCode: "0", catAxisLabelFrequency: 5, showCatAxisTitle: true, catAxisTitle: "代",
    title: "每一代最好的 T(x)：贏一場要多久（千幀）", ...AXIS, objectName: "convergence frames",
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
    title: `第 40 代：${FRONT.length} 個全在前緣上，越右下越好`, ...AXIS, objectName: "pareto front",
  });
  const g0 = GENS[0], gb = GENS.find((g) => Math.round(g.best_frames_per_win) === Math.round(PICK.mean_frame));
  next(s, "→ 但這是在模擬器裡、而且對手都看過。換了對手、換到實機，還行嗎？");
  source(s, `第 0 代 ${fmt(g0.best_frames_per_win)} 幀、勝率 ${pct(g0.its_win_rate)} → 第 ${gb.generation} 代 ${fmt(gb.best_frames_per_win)} 幀、${pct(gb.its_win_rate)}；勝率、時間都是模擬器裡對 76 場的平均`);
  // 挑中的方案：照數量排，名稱用遊戲內的兵種名（Boris、特斯拉步兵照報告用語）
  const NAME = { APOC: "天啟坦克", HTK: "防空履帶車", V3: "V3 火箭車", HTNK: "犀牛坦克", E2: "動員兵", FLAKT: "防空步兵", BORIS: "Boris", SHK: "特斯拉步兵",
    HARV: "採礦車", SENGINEER: "工程師", NAINDP: "工業工廠" };
  const list = (o) => Object.entries(o).sort((a, b) => b[1] - a[1]).map(([k, n]) => `${NAME[k] || k} ${n}`).join("、");
  const total = Object.values(PICK.army).reduce((a, b) => a + b, 0);
  box(s, [
    { text: `挑中的方案 x*（共 ${total} 隻）`, options: { bold: true, color: C.accent1, breakLine: true } },
    { text: list(PICK.army), options: { bold: true, breakLine: true } },
    { text: `開局先多蓋：${list(PICK.early)}`, options: { fontSize: 11, color: C.text2 } },
  ], 0.6, 3.82, 8.8, 0.88, { align: "left", fontSize: 12, margin: 0.1, fill: { color: C.background2 }, line: { color: C.accent1, width: 1 }, objectName: "picked plan" });
  s.addNotes(`（約 20 秒）跑完的結果：左邊是每一代最好的 T，一開始贏一場要 4 萬 6 千幀，第 ${gb.generation} 代降到 3 萬 5 千，勝率從 68% 爬到 88%。右邊是第 40 代的 60 個方案，全部都在前緣上，越右下越好；我從這 60 個裡挑 T 最小的 1 個。藍點是我挑的，紅點是之前實機用的舊方案，演算法找到的勝率更高也更快。挑中的方案是天啟坦克 12 台、防空履帶車 10 台、V3 火箭車 7 台，再配一些犀牛坦克和步兵，一共 40 隻。但這些都是在模擬器裡，而且對手都看過，所以要驗證。`);
}

// ================================================================ 8. ③ validation (~25 s)
{
  const s = slide("結果", "③ 驗證：換對手考試，再上實機");
  crumb(s, 2);
  const plans = [["v22_pick", "NSGA-II 找的"], ["live_APOC10", "舊方案"]];
  s.addChart(pres.charts.BAR, [
    { name: `找方案時用的 ${cmp("v22_pick", "train").games} 場`, labels: plans.map((p) => p[1]), values: plans.map(([k]) => Math.round(cmp(k, "train").win_rate * 100)) },
    { name: `藏起來的 ${cmp("v22_pick", "held").games} 場`, labels: plans.map((p) => p[1]), values: plans.map(([k]) => Math.round(cmp(k, "held").win_rate * 100)) },
  ], {
    x: 0.5, y: 1.2, w: 4.6, h: 3.5, barDir: "col", barGrouping: "clustered", chartColors: [HEX.accent3, HEX.accent1],
    showValue: true, dataLabelPosition: "outEnd", dataLabelFormatCode: '0"%"', valAxisMinVal: 0, valAxisMaxVal: 100,
    valAxisLabelFormatCode: '0"%"', showLegend: true, legendPos: "b", title: "換對手：模擬勝率", ...AXIS, objectName: "validation chart",
  });
  const dep = avg(LIVE.map((g) => g.depart)), win = avg(LIVE_WINS.map((g) => g.victory));
  text(s, "上實機：對冷酷電腦連打 10 場", { x: 5.5, y: 1.3, w: 3.9, h: 0.35, fontSize: 14, bold: true, color: C.accent1 });
  stat(s, 5.5, 1.75, 1.8, `${LIVE_WINS.length}／${LIVE.length}`, "全贏，沒輸也沒逾時", C.accent5);
  stat(s, 7.5, 1.75, 1.9, `${mins(win)} 分`, "平均多久打贏", C.text1);
  text(s, `出門時間：實機平均第 ${fmt(dep)} 幀，模擬猜 ${fmt(PICK.ready)}，幾乎一樣`, { x: 5.5, y: 3.05, w: 3.9, h: 0.6, fontSize: 12 });
  text(s, "樣本上的最佳解，換到新樣本通常會變差（過度配適）→ 要做樣本外測試", { x: 5.5, y: 3.75, w: 3.9, h: 0.6, fontSize: 11.5, bold: true, color: C.accent1 });
  next(s, "→ 兩個都會掉，NSGA-II 找的掉得少；實機也打得贏。來看其中一場");
  source(s, "38 場是 11/12 之後才打的對局，搜尋時沒當過對手；results/v22_compare_20261213.json、logs/series_v23_20261214.tsv");
  s.addNotes(`（約 25 秒）第三步驗證。在 76 場樣本上找到的最佳解，換到沒看過的對手通常會變差，這是過度配適，所以要做樣本外測試。拿藏起來的 38 場，NSGA-II 找的從 88% 掉到 74%，舊方案從 78% 直接掉到 50%，所以演算法找的換了對手比較穩。再上實機，對冷酷電腦連打 10 場，10 場全贏，平均 ${mins(win)} 分鐘打完，出門時間也跟模擬猜的幾乎一樣。來看其中一場。`);
}

// ================================================================ 9. video (~90 s)
// 影片下緣留空：播放時 PowerPoint 的控制列會疊在影片正下方，下面不放字
{
  const s = slide("結果", "實機影片：從開局一路打到贏");
  crumb(s, 2);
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
  s.addNotes("（約 90 秒，影片有配樂、自己會播，不用一直講）左上是遊戲畫面，右上是同一時間的全地圖，紅色是我的 AI、藍色是電腦，下面是雙方兵力。前面一段是程式自己在蓋東西、派工程師去佔油井；兵蓋齊了就一起出門，先在電腦基地外面集合，到齊才衝進去。可以看下面 電腦的建築數字一路往下掉，最後電腦被打敗。");
}

// ================================================================ 10. wrap-up (~15 s)
pres.addSection({ title: "總結" });
{
  const s = slide("總結", "總結：兩個問題，三步解決");
  const rows = [
    ["① 評分", "目標函數沒有公式？", "自己寫模擬器求目標值，用 110 場實機紀錄校正（R² 0.09 → 0.48）"],
    ["② 搜尋", "多目標、整數、不可微？", `NSGA-II 找 Pareto 前緣，再挑 T(x) 最小的；第 13 代收斂，勝率 ${pct(PICK.win_rate)}`],
    ["③ 驗證", "會不會過度配適？", `樣本外測試：沒看過的對局 ${pct(cmp("v22_pick", "held").win_rate)}，實機 ${LIVE_WINS.length} 戰 ${LIVE_WINS.length} 勝`],
  ];
  rows.forEach(([tag, q, a], i) => {
    const y = 1.35 + i * 0.85;
    s.addText(tag, { shape: pres.shapes.ROUNDED_RECTANGLE, rectRadius: 0.06, x: 0.6, y, w: 1.1, h: 0.62, fill: { color: C.accent1 },
      color: C.background1, fontSize: 13, bold: true, align: "center", valign: "middle", margin: 0, objectName: `wrap tag ${i + 1}` });
    text(s, [{ text: q, options: { bold: true, breakLine: true } }, { text: a, options: { color: C.text2, fontSize: 12 } }], { x: 1.9, y: y + 0.02, w: 7.5, h: 0.62, fontSize: 13 });
  });
  text(s, "還沒做到的：只試過一張地圖、一種對手；方案開打前就固定，不會臨時改", { x: 0.6, y: 4.0, w: 8.8, h: 0.35, fontSize: 11.5, color: C.text2 });
  text(s, "謝謝大家", { x: 0.6, y: 4.5, w: 8.8, h: 0.55, fontSize: 24, bold: true, color: C.text1, align: "center" });
  s.addNotes("（約 15 秒）總結一下，一開始的兩個問題：怎麼評分，我自己寫了模擬器，再用實機紀錄校正；怎麼找，用 NSGA-II 先留下前緣再挑；最後驗證，換對手還是比較穩，實機 10 戰 10 勝。還沒做到的是換地圖、換對手。謝謝大家。");
}

pres.writeFile({ fileName: OUT }).then(() => applyTheme(OUT, THEME)).then(() => console.log("wrote " + OUT));
