const pptxgen = require("pptxgenjs");
const React = require("react");
const { renderToStaticMarkup } = require("react-dom/server");
const sharp = require("sharp");
const fa = require("react-icons/fa6");
const { applyTheme } = require(process.env.SKILL + "/scripts/apply_theme.js");

const THEME = {
  name: "RVCE PACE",
  headFontFace: "Cambria",
  bodyFontFace: "Calibri",
  colors: {
    dk1: "1F2937", lt1: "FFFFFF", dk2: "0B2E4F", lt2: "E6F0F8",
    accent1: "005893", accent2: "0098B8", accent3: "B42318", accent4: "1D7A3E",
    accent5: "C2410C", accent6: "6B7280", hlink: "005893", folHlink: "6B7280",
  },
};
const HEX = { navy: "0B2E4F", blue: "005893", teal: "0098B8", red: "B42318", green: "1D7A3E", orange: "C2410C", grey: "6B7280", light: "E6F0F8", line: "BBD6EA", text: "1F2937", muted: "4B5563", grid: "E5E7EB" };

const pres = new pptxgen();
pres.layout = "LAYOUT_WIDE"; // 13.333 x 7.5
pres.theme = { headFontFace: THEME.headFontFace, bodyFontFace: THEME.bodyFontFace };
pres.title = "PACE: Dynamic Load-Balanced Partitioning under Workload Skew";
pres.author = "RVCE CSE (Data Science)";
const C = pres.SchemeColor;
const W = 13.333;

// ---------- layouts
pres.defineSlideMaster({
  title: "TITLE_SLIDE",
  background: { path: "bg_title.jpg" },
  objects: [
    { placeholder: { options: { name: "kicker", type: "body", x: 0.67, y: 2.0, w: 8.2, h: 0.4, fontSize: 14, bold: true, color: C.accent1, margin: 0 }, text: "" } },
    { placeholder: { options: { name: "title", type: "title", x: 0.67, y: 2.45, w: 8.4, h: 1.9, fontFace: "Cambria", fontSize: 32, bold: true, color: C.text2, valign: "top", align: "left", margin: 0 }, text: "" } },
    { placeholder: { options: { name: "sub", type: "body", x: 0.67, y: 4.45, w: 8.2, h: 0.9, fontSize: 18, italic: true, color: C.accent2, valign: "top", margin: 0 }, text: "" } },
    { placeholder: { options: { name: "dept", type: "body", x: 0.67, y: 5.45, w: 8.2, h: 0.7, fontSize: 14, color: C.text1, valign: "top", margin: 0 }, text: "" } },
  ],
});
pres.defineSlideMaster({
  title: "CONTENT",
  background: { path: "bg_content.jpg" },
  objects: [
    { placeholder: { options: { name: "title", type: "title", x: 0.67, y: 1.3, w: 12.0, h: 0.62, fontFace: "Cambria", fontSize: 30, bold: true, color: C.text2, valign: "top", margin: 0 }, text: "" } },
  ],
  slideNumber: { x: 12.45, y: 7.0, w: 0.5, h: 0.3, fontSize: 10, color: "6B7280", align: "right" },
});

// ---------- helpers
async function icon(Comp, color = "FFFFFF", size = 256) {
  const svg = renderToStaticMarkup(React.createElement(Comp, { color: "#" + color, size }));
  const buf = await sharp(Buffer.from(svg)).png().toBuffer();
  return "image/png;base64," + buf.toString("base64");
}
const ICONS = {};
async function loadIcons() {
  const list = {
    hash: fa.FaHashtag, shuffle: fa.FaShuffle, split: fa.FaCodeBranch, move: fa.FaRightLeft,
    car: fa.FaCar, wiki: fa.FaWikipediaW, hashtag: fa.FaHashtag, cart: fa.FaCartShopping, iot: fa.FaMicrochip, card: fa.FaCreditCard,
    fire: fa.FaFire, layers: fa.FaLayerGroup, clock: fa.FaClock, gauge: fa.FaGaugeHigh, scale: fa.FaScaleBalanced, chart: fa.FaChartLine,
    check: fa.FaCircleCheck, flask: fa.FaFlask, code: fa.FaCode, cube: fa.FaCube, route: fa.FaRoute, bolt: fa.FaBolt,
    target: fa.FaBullseye, lock: fa.FaLock, magnify: fa.FaMagnifyingGlassChart, book: fa.FaBookOpen, gears: fa.FaGears,
    warn: fa.FaTriangleExclamation, trophy: fa.FaTrophy, server: fa.FaServer, database: fa.FaDatabase, display: fa.FaDisplay,
  };
  for (const [k, v] of Object.entries(list)) ICONS[k] = await icon(v);
}
function iconCircle(s, key, x, y, d = 0.5, fill = C.accent1) {
  s.addShape(pres.shapes.OVAL, { x, y, w: d, h: d, fill: { color: fill }, line: { color: fill }, objectName: "icon-bg-" + key });
  s.addImage({ data: ICONS[key], x: x + d * 0.24, y: y + d * 0.24, w: d * 0.52, h: d * 0.52, altText: key + " icon" });
}
function card(s, x, y, w, h, opts = {}) {
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, {
    x, y, w, h, rectRadius: 0.08, fill: { color: opts.fill || C.background2 },
    line: { color: opts.line || "BBD6EA", width: 0.75 }, objectName: opts.name || "card",
  });
}
function text(s, t, x, y, w, h, o = {}) {
  s.addText(t, { x, y, w, h, isTextBox: true, margin: 0, fontSize: 14, color: C.text1, valign: "top", ...o });
}
function bullets(items, o = {}) {
  return items.map((t, i) => {
    const run = typeof t === "string" ? [{ text: t }] : t;
    return run.map((r, j) => ({
      text: r.text,
      options: { ...(j === 0 ? { bullet: { indent: 14 } } : {}), ...(r.options || {}), ...(j === run.length - 1 && i < items.length - 1 ? { breakLine: true } : {}), paraSpaceAfter: o.space ?? 6 },
    }));
  }).flat();
}
const B = (t) => ({ text: t, options: { bold: true } });
function band(s, t, y = 6.42, h = 0.48) {
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: 0.67, y, w: 12.0, h, rectRadius: 0.06, fill: { color: C.text2 }, line: { color: C.text2 }, objectName: "takeaway" });
  text(s, t, 0.9, y, 11.6, h, { fontSize: 14, color: C.background1, valign: "middle" });
}
function table(s, rows, o) {
  const head = rows[0].map((h) => ({ text: h, options: { bold: true, color: "FFFFFF", fill: { color: HEX.navy } } }));
  const body = rows.slice(1).map((r, i) => r.map((c) => (typeof c === "object" ? c : { text: String(c), options: { fill: { color: i % 2 ? "F5F9FC" : "FFFFFF" } } })));
  s.addTable([head, ...body], {
    x: 0.67, y: o.y ?? 2.15, w: 12.0, colW: o.colW, fontSize: o.fontSize ?? 12, fontFace: "Calibri", color: HEX.text,
    border: { type: "solid", pt: 0.5, color: "D1D5DB" }, margin: [3, 6, 3, 6], valign: "middle", rowH: o.rowH,
  });
}
function caption(s, t, y = 6.95) {
  text(s, t, 0.67, y, 11.5, 0.3, { fontSize: 10, italic: true, color: C.accent6 });
}
const SECTIONS = {};
function slide(section, title, notes) {
  if (!SECTIONS[section]) { pres.addSection({ title: section }); SECTIONS[section] = true; }
  const s = pres.addSlide({ masterName: "CONTENT", sectionTitle: section });
  s.addText(title, { placeholder: "title" });
  if (notes) s.addNotes(notes);
  return s;
}
const chartBase = {
  catAxisLabelColor: HEX.muted, valAxisLabelColor: HEX.muted, catAxisLabelFontFace: "+mn-lt", valAxisLabelFontFace: "+mn-lt",
  catAxisLabelFontSize: 11, valAxisLabelFontSize: 10, dataLabelFontFace: "+mn-lt", dataLabelFontSize: 11, dataLabelColor: HEX.text,
  valGridLine: { color: HEX.grid, size: 0.75 }, catGridLine: { style: "none" }, titleFontFace: "+mn-lt", titleColor: HEX.navy, titleFontSize: 13,
  legendFontFace: "+mn-lt", legendFontSize: 11, legendColor: HEX.muted,
};

async function main() {
  await loadIcons();

  // ===================================================== 1 TITLE
  pres.addSection({ title: "Opening" });
  SECTIONS["Opening"] = true;
  {
    const s = pres.addSlide({ masterName: "TITLE_SLIDE", sectionTitle: "Opening" });
    s.addText("Stream Processing & Analytics | Course Project · Final Review", { placeholder: "kicker" });
    s.addText("Dynamic Load-Balanced Partitioning for Distributed Stream Processing under Workload Skew", { placeholder: "title" });
    s.addText("PACE: SLO-driven, cost-aware key splitting. Built, tested on fresh data and measured in Flink", { placeholder: "sub" });
    s.addText([{ text: "Department of Computer Science & Engineering (Data Science)", options: { breakLine: true } }, { text: "RV College of Engineering, Bengaluru" }], { placeholder: "dept" });
    s.addNotes("Same topic as our proposal: routing keyed data when a few keys carry most of the traffic. This review covers what we built (PACE and its revision PACE-2), how we tested it, and what the results support, including where it loses.");
  }

  // ===================================================== 2 INTRODUCTION
  {
    const s = slide("Opening", "Introduction", "Hash routing sends every record of a key to one worker. On our recorded Wikimedia trace the busiest of 16 workers carries 7.6 times the mean load in a typical 10 s window; a uniform stream would give about 1.4. The others are milder but all sit above that floor. This is measured on real recordings, replacing the simulated chart in the proposal.");
    card(s, 0.67, 2.15, 5.3, 4.1);
    iconCircle(s, "fire", 0.95, 2.4, 0.5, C.accent3);
    text(s, "Why skew hurts", 1.6, 2.47, 4.0, 0.4, { fontSize: 18, bold: true, color: C.text2 });
    text(s, bullets([
      "Engines route by key: worker = hash(key) mod N",
      "Real keys follow power laws: a few zones, wikis or posts carry most events",
      "The busiest worker sets the pace; the others sit idle",
      "Result: backpressure and a long p99 latency tail",
      "Skew moves: the hot set changes hour by hour",
    ]), 0.95, 3.1, 4.8, 3.0, { fontSize: 15 });
    const traces = [["W2 wiki", 7.56], ["W1 zone × hour", 1.76], ["W2 page title", 1.72], ["W3 hashtag", 1.69], ["W1 taxi zone", 1.66], ["W1 origin–dest", 1.37], ["W3 liked post", 1.18]];
    s.addChart(pres.charts.BAR, [{ name: "Hash imbalance λ", labels: traces.map((t) => t[0]), values: traces.map((t) => t[1]) }], {
      ...chartBase, x: 6.25, y: 2.15, w: 6.42, h: 4.1, barDir: "bar", catAxisOrientation: "maxMin",
      chartColors: [HEX.blue], showValue: true, dataLabelPosition: "outEnd", dataLabelFormatCode: "0.00", showLegend: false,
      showTitle: true, title: "Busiest ÷ mean worker load under hash routing, P = 16", valAxisMinVal: 0, valAxisMaxVal: 8.5, valAxisMajorUnit: 2,
    });
    band(s, "Measured on our recorded traces: hash routing leaves one worker at 7.6× the mean on Wikimedia edits (uniform floor ≈ 1.4).");
  }

  // ===================================================== 3 BACKGROUND
  {
    const s = slide("Background", "Background: Four Ways to Route Keyed Streams", "Every scheme trades balance against state and merge cost. Key splitting sits in between, and is where PACE lives. Repartitioning moves state at runtime, which PACE avoids by changing routing only at window boundaries.");
    const cols = [
      ["hash", "Key grouping (hash)", ["+ State stays on one worker", "− One hot key overloads one worker"], "Flink keyBy, Kafka Streams"],
      ["shuffle", "Shuffle grouping", ["+ Near-perfect balance", "− Every key on every worker: state × N, costly merge"], "Round-robin + merge"],
      ["split", "Key splitting", ["+ Hot keys spread over a few workers", "− Merge cost grows with the splits"], "PKG, D-Choices, CheckCo, PACE"],
      ["move", "Repartition + migrate", ["+ Works for any operator", "− Moving state costs pauses"], "Megaphone, Meces, Fugue"],
    ];
    cols.forEach(([ic, h, pts, ex], i) => {
      const x = 0.67 + i * 3.06, w = 2.86;
      card(s, x, 2.15, w, 3.85, { fill: i === 2 ? "D7E9F5" : undefined, line: i === 2 ? "005893" : undefined });
      iconCircle(s, ic, x + 0.25, 2.4, 0.55, i === 2 ? C.accent1 : C.accent2);
      text(s, h, x + 0.25, 3.1, w - 0.5, 0.4, { fontSize: 16, bold: true, color: C.text2 });
      text(s, pts.map((p, j) => ({ text: p, options: { breakLine: j < pts.length - 1, color: p.startsWith("+") ? HEX.green : HEX.red, paraSpaceAfter: 8 } })), x + 0.25, 3.6, w - 0.5, 1.6, { fontSize: 14 });
      text(s, [{ text: "Examples: ", options: { bold: true } }, { text: ex }], x + 0.25, 5.3, w - 0.5, 0.6, { fontSize: 12, color: C.accent6 });
    });
    band(s, "Our focus: key splitting, compared with hashing, shuffling and Flink's own skew fixes on the same data.");
  }

  // ===================================================== 4 RELATED WORK (one slide)
  {
    const s = slide("Background", "Related Work at a Glance", "Fifteen years of work in one table. Splitting hot keys works (PKG, D-Choices). Holistic partitioning and Dalton already model merge cost, so we do not claim cost-awareness as new. Recent work (FlexSP, CheckCo, Sa-Stream, Pd-Stream) splits more selectively but is judged on balance or throughput, not on a latency target. Sa-Stream and Pd-Stream are the closest published work; we did not reimplement them. CheckCo* is our reimplementation and became the strongest rival.");
    const D = "●", P = "partial";
    const rows = [
      ["PKG (ICDE 2015)", D, "", "", "", "", ""],
      ["D-/W-Choices (ICDE 2016)", D, P, "", "", "", ""],
      ["Holistic (PVLDB 2017)", D, D, "", "", "", ""],
      ["Dalton (PVLDB 2022)", D, D, "", "", "", ""],
      ["FlexSP (ICPP 2024)", D, D, "", "", "", ""],
      ["Sa-Stream / Pd-Stream (2026)", D, P, D, "", "", ""],
      ["CheckCo (arXiv 2026)", D, P, "", "", "", ""],
    ];
    const hl = (t) => ({ text: t, options: { bold: true, color: HEX.navy, fill: { color: "D7E9F5" } } });
    const last = ["PACE / PACE-2 (ours)", D, D, "tried: no gain", "● synthetic cost", D, D].map(hl);
    table(s, [["Work", "Splits keys", "Merge cost", "Predicts keys", "Per-tuple cost", "p99 target", "vs Flink fixes"], ...rows, last],
      { colW: [3.3, 1.4, 1.4, 1.6, 1.7, 1.3, 1.3], fontSize: 13, rowH: 0.42 });
    band(s, "● reported · partial = a partial form · blank = not seen. What PACE adds: a p99 target and a head-to-head with Flink's own skew fixes.", 6.25, 0.55);
  }

  // ===================================================== 9 GAP & NOVELTY
  {
    const s = slide("Problem", "Research Gap and What We Claim", "We kept the six gaps from the proposal. The three planned algorithms (forecast, cost, SLO) were merged into one planner, PACE, because each alone was weak. We claim the formulation and the study, not that forecasting or cost-awareness are new: related work covers each.");
    card(s, 0.67, 2.15, 5.6, 4.1);
    text(s, "Gaps found (proposal)", 0.95, 2.35, 5.0, 0.4, { fontSize: 18, bold: true, color: C.text2 });
    text(s, bullets([
      [B("G1 "), { text: "No head-to-head test on one modern engine" }],
      [B("G2 "), { text: "Never compared with Flink's own skew fixes" }],
      [B("G3 "), { text: "Data is synthetic or 2008–2013 web traces" }],
      [B("G4 "), { text: "Detection reacts after skew appears" }],
      [B("G5 "), { text: "Load counted in tuples, not processing time" }],
      [B("G6 "), { text: "Goal is balance, not a latency target" }],
    ], { space: 7 }), 0.95, 2.9, 5.1, 3.2, { fontSize: 15 });
    const claims = [
      ["target", "SLO-constrained minimum fan-out", "G6: fewest splits that keep every worker under a cap derived from the p99 target"],
      ["scale", "Cost-weighted, uncertainty-aware loads", "G5: plan on rate × per-key cost (simulated, not measured), with an upper-quantile margin"],
      ["lock", "Re-planning without state migration", "Routing changes only at window ends; two-stage aggregation stays exact"],
      ["flask", "An open comparative study", "G1–G3: 11 partitioners, 3 real traces + synthetic, measured in Flink"],
    ];
    claims.forEach(([ic, h, d], i) => {
      const y = 2.15 + i * 1.03;
      card(s, 6.55, y, 6.12, 0.9, { fill: "FFFFFF" });
      iconCircle(s, ic, 6.75, y + 0.2, 0.5, i === 3 ? C.accent2 : C.accent1);
      text(s, h, 7.45, y + 0.1, 5.0, 0.32, { fontSize: 15, bold: true, color: C.text2 });
      text(s, d, 7.45, y + 0.43, 5.1, 0.45, { fontSize: 12.5, color: C.accent6 });
    });
    band(s, "G4 (prediction) did not hold up: the seasonal forecaster never beat plain EWMA, so that claim is withdrawn.");
  }

  // ===================================================== 11 PROBLEM
  {
    const s = slide("Problem", "Problem Statement", "We sharpened the question into an optimisation problem per window. The cap comes from the latency target through a queueing approximation, so the planner never needs perfect balance, only every worker below the cap.");
    card(s, 0.67, 2.15, 6.2, 4.1);
    text(s, "The question", 0.95, 2.35, 5.6, 0.4, { fontSize: 18, bold: true, color: C.text2 });
    text(s, "Keys are skewed and the hot set moves. How should the engine route keys so that p99 latency stays under a target T, while splitting as few keys as possible and keeping results exact?", 0.95, 2.85, 5.7, 1.2, { fontSize: 15 });
    text(s, "Per window, we decide", 0.95, 4.15, 5.6, 0.35, { fontSize: 15, bold: true, color: C.accent1 });
    text(s, bullets(["whether to split each hot key, and into how many pieces s_k", "which workers get the pieces", "when the plan changes (window boundaries only)"]), 0.95, 4.55, 5.7, 1.5, { fontSize: 14.5 });
    card(s, 7.15, 2.15, 5.52, 4.1, { fill: "FFFFFF" });
    iconCircle(s, "target", 7.4, 2.38, 0.5);
    text(s, "Formulation", 8.05, 2.45, 4.3, 0.4, { fontSize: 18, bold: true, color: C.text2 });
    text(s, [
      { text: "minimise   F = Σ s_k", options: { breakLine: true, bold: true, color: HEX.navy } },
      { text: "subject to   ρ_i ≤ C(T) for every worker i", options: { breakLine: true, bold: true, color: HEX.navy } },
      { text: " ", options: { breakLine: true, fontSize: 8 } },
      { text: "ρ_i: worker load = cold keys + pieces ℓ_k / s_k", options: { breakLine: true } },
      { text: "ℓ_k = rate × per-key cost (not tuple count)", options: { breakLine: true } },
      { text: "C(T): utilisation cap from the p99 target (M/G/1), corrected online", options: { breakLine: true } },
      { text: "F counts partial results and state copies per window" },
    ], 7.4, 3.05, 5.05, 3.0, { fontSize: 14.5, fontFace: "Calibri", paraSpaceAfter: 6 });
    band(s, "Goal: meet the p99 target with the fewest splits, exact results, and no state migration.");
  }

  // ===================================================== 13 ARCHITECTURE
  {
    const s = slide("Methodology", "Methodology: System Architecture", "One trace feeds both paths. The simulator scores every policy with the same queue model. The Flink job replays the same routing tables to prove exactness and that the simulator's routing matches Flink's. Everything is logged and shown in the dashboard.");
    const box = (x, y, w, h, t, sub, fill, line) => {
      card(s, x, y, w, h, { fill, line });
      text(s, [{ text: t, options: { bold: true, breakLine: !!sub, color: HEX.navy } }, ...(sub ? [{ text: sub, options: { color: HEX.muted, fontSize: 11 } }] : [])], x + 0.1, y + 0.05, w - 0.2, h - 0.1, { fontSize: 13, align: "center", valign: "middle" });
    };
    const arrow = (x1, y1, x2, y2) => s.addShape(pres.shapes.LINE, { x: x1, y: y1, w: x2 - x1, h: y2 - y1, line: { color: "6B7280", width: 1.25, endArrowType: "triangle" } });
    ["NYC TLC trips|W1 · 2 months", "Wikimedia edits|W2 · recorded", "Bluesky posts|W3 · recorded", "Zipf generator|W4 · synthetic"].forEach((t, i) => {
      const [a, b] = t.split("|"); box(0.67 + i * 3.06, 2.1, 2.86, 0.72, a, b, "FFFFFF");
    });
    box(0.67, 3.08, 12.0, 0.5, "Per-epoch key counts (10 s windows) · same input for every policy", null, "F5F9FC");
    for (let i = 0; i < 4; i++) arrow(2.1 + i * 3.06, 2.82, 2.1 + i * 3.06, 3.08);
    // two paths
    card(s, 0.67, 3.85, 5.85, 2.05, { fill: "D7E9F5", line: "005893" });
    text(s, "Trace-driven simulator (Python)", 0.85, 3.93, 5.5, 0.35, { fontSize: 14, bold: true, color: C.accent1 });
    box(0.85, 4.35, 1.75, 0.85, "Policy", "11 partitioners");
    box(2.8, 4.35, 1.75, 0.85, "Worker queues", "Lindley FIFO");
    box(4.6, 4.35, 1.75, 0.85, "Scores", "p99, attainment");
    arrow(2.6, 4.78, 2.8, 4.78); arrow(4.55, 4.78, 4.6, 4.78);
    text(s, "PACE control loop: forecast → cost → cap → plan", 0.85, 5.35, 5.5, 0.4, { fontSize: 12.5, italic: true, color: C.text2 });
    card(s, 6.82, 3.85, 5.85, 2.05, { fill: "FFFFFF" });
    text(s, "Apache Flink 1.20 job (Java 17)", 7.0, 3.93, 5.5, 0.35, { fontSize: 14, bold: true, color: C.accent1 });
    box(7.0, 4.35, 1.75, 0.85, "RouteAssigner", "writes route id");
    box(8.92, 4.35, 1.75, 0.85, "Partial agg", "route, key, window");
    box(10.74, 4.35, 1.75, 0.85, "Final merge", "key, window");
    arrow(8.75, 4.78, 8.92, 4.78); arrow(10.67, 4.78, 10.74, 4.78);
    text(s, "Exactness check · routing fidelity · measured latency", 7.0, 5.35, 5.5, 0.4, { fontSize: 12.5, italic: true, color: C.text2 });
    arrow(3.6, 3.58, 3.6, 3.85); arrow(9.7, 3.58, 9.7, 3.85);
    box(0.67, 6.12, 3.9, 0.62, "Results (Parquet, aggregates)", null, "FFFFFF");
    box(4.72, 6.12, 3.9, 0.62, "Paper figures + statistics", null, "FFFFFF");
    box(8.77, 6.12, 3.9, 0.62, "Interactive dashboard (Next.js)", null, "FFFFFF");
  }

  // ===================================================== 15 PROPOSED ALGORITHM: PACE pipeline
  pres.addSection({ title: "Proposed algorithm" }); SECTIONS["Proposed algorithm"] = true;
  {
    const s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Proposed algorithm" });
    s.addText("Proposed Algorithm: PACE", { placeholder: "title" });
    s.addNotes("PACE stands for predictive, cost-aware, SLO-driven key splitting. Each window it forecasts each hot key's load, multiplies by per-key cost, turns the latency target into a utilisation cap, and builds the cheapest plan that fits under the cap. The plan applies from the next window boundary, so no state is migrated.");
    text(s, "Predictive · cost-aware · SLO-driven key splitting, re-planned every window", 0.67, 1.95, 12.0, 0.4, { fontSize: 16, italic: true, color: C.accent2 });
    const steps = [
      ["magnify", "1 · Track", "Exact per-window counts find the hot keys; cold keys stay hashed"],
      ["chart", "2 · Forecast", "EWMA (+ seasonal) share of next window, with an upper-quantile margin"],
      ["gauge", "3 · Weigh", "load ℓ_k = rate × per-key cost (simulator: true cost + 10 % noise)"],
      ["target", "4 · Cap", "p99 target T → utilisation cap C via M/G/1, corrected by a controller"],
      ["layers", "5 · Plan", "fewest pieces per key; place on least-loaded workers (list scheduling)"],
      ["clock", "6 · Apply", "switch at the window boundary; partials merge exactly downstream"],
    ];
    steps.forEach(([ic, h, d], i) => {
      const x = 0.67 + i * 2.02, y = 2.6;
      card(s, x, y, 1.86, 2.9, { fill: i === 3 || i === 4 ? "D7E9F5" : undefined, line: i === 3 || i === 4 ? "005893" : undefined });
      iconCircle(s, ic, x + 0.62, y + 0.25, 0.62, i === 3 || i === 4 ? C.accent1 : C.accent2);
      text(s, h, x + 0.12, y + 1.0, 1.62, 0.4, { fontSize: 15, bold: true, color: C.text2, align: "center" });
      text(s, d, x + 0.15, y + 1.45, 1.56, 1.4, { fontSize: 12.5, align: "center" });
    });
    card(s, 0.67, 5.72, 5.9, 1.05, { fill: "FFFFFF" });
    iconCircle(s, "gears", 0.87, 5.98, 0.5);
    text(s, [{ text: "SLO controller: ", options: { bold: true, color: HEX.navy } }, { text: "observed p99 vs 0.8·T nudges the cap each window (integral control with a safety setpoint)" }], 1.55, 5.82, 4.9, 0.85, { fontSize: 13, valign: "middle" });
    card(s, 6.77, 5.72, 5.9, 1.05, { fill: "FFFFFF" });
    iconCircle(s, "lock", 6.97, 5.98, 0.5);
    text(s, [{ text: "Exact without migration: ", options: { bold: true, color: HEX.navy } }, { text: "partial by (route, key, window), merge by (key, window): equals single-stage for count, sum, min, max, HLL" }], 7.65, 5.82, 4.9, 0.85, { fontSize: 13, valign: "middle" });
  }

  // ===================================================== 16 PLANNER
  {
    const s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Proposed algorithm" });
    s.addText("PACE Planner: From a Latency Target to a Plan", { placeholder: "title" });
    s.addNotes("Left: the equations. The p99 approximation is monotone in utilisation, so bisection gives the largest utilisation that meets T. Right: the planner, which is deterministic so every routing subtask computes the same plan. Python and Java implementations agree bit-for-bit on 300 random cases.");
    card(s, 0.67, 2.15, 5.5, 4.6, { fill: "FFFFFF" });
    text(s, "Key equations", 0.92, 2.3, 5.0, 0.4, { fontSize: 18, bold: true, color: C.text2 });
    text(s, [
      { text: "Latency model (M/G/1 tail)", options: { bold: true, color: HEX.blue, breakLine: true } },
      { text: "p99(ρ) ≈ E[S] + θ(ρ)·ln(100ρ),  θ = E[S](1+C²)/(2(1−ρ))", options: { breakLine: true, fontFace: "Cambria" } },
      { text: " ", options: { breakLine: true, fontSize: 6 } },
      { text: "Cap from the target", options: { bold: true, color: HEX.blue, breakLine: true } },
      { text: "ρ* = largest ρ with p99(ρ) ≤ T;   C = clip(κ·ρ*, 0.3, 0.97)", options: { breakLine: true, fontFace: "Cambria" } },
      { text: " ", options: { breakLine: true, fontSize: 6 } },
      { text: "Piece size and number of pieces", options: { bold: true, color: HEX.blue, breakLine: true } },
      { text: "g = max(C − L/P, g_min·C);   s_k = min(P, ⌈ℓ⁺_k / g⌉)", options: { breakLine: true, fontFace: "Cambria" } },
      { text: " ", options: { breakLine: true, fontSize: 6 } },
      { text: "Online correction", options: { bold: true, color: HEX.blue, breakLine: true } },
      { text: "κ ← κ · exp(−γ·ln(p99_obs / 0.8T))", options: { fontFace: "Cambria" } },
    ], 0.92, 2.8, 5.1, 3.8, { fontSize: 15.5 });
    card(s, 6.45, 2.15, 6.22, 4.6);
    text(s, "PACE-PLAN, once per window", 6.7, 2.3, 5.7, 0.4, { fontSize: 18, bold: true, color: C.text2 });
    const steps = [
      "If total load L > P·C, relax the cap and flag the plan at-risk",
      "Piece cap g from the slack C − L/P",
      "Pieces per hot key: s_k = ⌈ℓ⁺_k / g⌉ (PACE-lazy: ⌈ℓ⁺_k / C⌉)",
      "Place pieces, largest first, on the least-loaded worker not holding the key",
      "Repair: while a worker is over C, move a key or split once more",
      "Merge back tiny pieces, within a churn budget",
    ];
    steps.forEach((t, i) => {
      const y = 2.85 + i * 0.62;
      s.addShape(pres.shapes.OVAL, { x: 6.7, y: y + 0.05, w: 0.38, h: 0.38, fill: { color: C.accent1 }, line: { color: C.accent1 }, objectName: "step" + i });
      text(s, String(i + 1), 6.7, y + 0.05, 0.38, 0.38, { fontSize: 12, bold: true, color: C.background1, align: "center", valign: "middle" });
      text(s, t, 7.25, y, 5.25, 0.5, { fontSize: 13.5, valign: "middle" });
    });
  }

  // ===================================================== 17 PACE-2
  {
    const s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Proposed algorithm" });
    s.addText("PACE-2: The Revision, Frozen Before Testing", { placeholder: "title" });
    s.addNotes("PACE lost on low-rate real traces and on part of the synthetic grid. We diagnosed why, added five changes, tuned them only on a held-out synthetic seed and the tuning half of the Wikimedia data, then froze the parameters before running on fresh data.");
    const comps = [
      ["C", "Holder choice", "A split key's record goes to whichever of its holders is least loaded right now"],
      ["D", "Drain-aware plan", "Backlog left from the last window is added to a worker's load before placing"],
      ["E", "In-window escalation", "A key the forecast missed is spread as soon as its count passes the per-worker share"],
      ["P", "LPT placement", "Unsplit hot keys go to the least-loaded worker, largest first (LPT)"],
      ["M", "Pooled margin", "Per-key uncertainty margins pooled (√Σm² / Σm) instead of added"],
    ];
    comps.forEach(([l, h, d], i) => {
      const x = 0.67 + i * 2.43;
      card(s, x, 2.15, 2.25, 2.95, { fill: "FFFFFF" });
      s.addShape(pres.shapes.OVAL, { x: x + 0.82, y: 2.35, w: 0.62, h: 0.62, fill: { color: C.accent1 }, line: { color: C.accent1 }, objectName: "comp" + l });
      text(s, l, x + 0.82, 2.35, 0.62, 0.62, { fontSize: 22, bold: true, color: C.background1, align: "center", valign: "middle", fontFace: "Cambria" });
      text(s, h, x + 0.12, 3.1, 2.01, 0.4, { fontSize: 15, bold: true, color: C.text2, align: "center" });
      text(s, d, x + 0.15, 3.55, 1.95, 1.5, { fontSize: 12.5, align: "center" });
    });
    card(s, 0.67, 5.3, 12.0, 1.0);
    iconCircle(s, "lock", 0.9, 5.55, 0.5, C.text2);
    text(s, [
      { text: "Protocol: ", options: { bold: true, color: HEX.navy } },
      { text: "tuned only on a held-out W4 seed and the W2 tuning half · parameters frozen · then run once on fresh data: new W4 seeds, a different Wikimedia day, a new Bluesky replay and unused taxi days." },
    ], 1.6, 5.38, 10.9, 0.85, { fontSize: 14, valign: "middle" });
    caption(s, "Frozen settings: drain 1.0, escalate 1.0, balance on, pooled margin on, setpoint 0.9. The paper's ablation removes each change in turn.", 6.5);
  }

  // ===================================================== 18 DATA & EVALUATION
  pres.addSection({ title: "Evaluation and results" }); SECTIONS["Evaluation and results"] = true;
  {
    const s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Evaluation and results" });
    s.addText("Methodology: Data, Metrics and Scoring Rule", { placeholder: "title" });
    s.addNotes("The scoring rule was written down before the fresh runs: per workload and parallelism cell, among policies that meet the target, the one with the fewest extra partials wins. Local-global aggregation is an upper bound and is excluded.");
    card(s, 0.67, 2.15, 3.85, 3.6);
    iconCircle(s, "database", 0.9, 2.35, 0.5);
    text(s, "Data", 1.55, 2.42, 2.8, 0.4, { fontSize: 18, bold: true, color: C.text2 });
    text(s, bullets([
      [B("W1 "), { text: "NYC TLC trips · key = zone" }], [B("W2 "), { text: "Wikimedia edits · key = wiki, title" }],
      [B("W3 "), { text: "Bluesky · key = liked post" }], [B("W4 "), { text: "Zipf s = 0.8–1.4, synthetic" }],
    ], { space: 8 }), 0.9, 3.05, 3.5, 2.9, { fontSize: 14.5 });
    card(s, 4.74, 2.15, 3.85, 3.6);
    iconCircle(s, "gauge", 4.97, 2.35, 0.5);
    text(s, "Metrics", 5.62, 2.42, 2.8, 0.4, { fontSize: 18, bold: true, color: C.text2 });
    text(s, bullets([
      [B("SLO attainment: "), { text: "share of 10 s windows with p99 ≤ T (T = 5× uncontended p99)" }],
      [B("Extra partials: "), { text: "partial results per window beyond one per key" }],
      [B("Imbalance λ: "), { text: "max ÷ mean worker load" }],
    ], { space: 8 }), 4.97, 3.05, 3.5, 2.9, { fontSize: 14 });
    card(s, 8.81, 2.15, 3.86, 3.6, { fill: "D7E9F5", line: "005893" });
    iconCircle(s, "trophy", 9.04, 2.35, 0.5);
    text(s, "Scoring rule (fixed first)", 9.69, 2.42, 2.9, 0.4, { fontSize: 16, bold: true, color: C.text2 });
    text(s, bullets([
      "Per (workload, P) cell, among policies with attainment ≥ 0.9, the fewest extra partials wins",
      "If none reaches 0.9, highest attainment wins",
      "35 fresh cells + 35 new-benchmark cells",
    ], { space: 8 }), 9.04, 3.05, 3.45, 2.9, { fontSize: 14 });
    band(s, "Compared: hash, round-robin, salting, PKG, D-/W-Choices*, CheckCo*, PACE, PACE-lazy, PACE-2 (* = our reimplementation)", 6.0, 0.5);
  }

  // ===================================================== RESULT 1: fresh data
  {
    const s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Evaluation and results" });
    s.addText("Result 1: Fresh Data, Most Wins but Not a Majority", { placeholder: "title" });
    s.addNotes("On data never used for design or tuning, frozen PACE-2 wins 16 of 35 cells under the pre-registered rule: the most of any policy, but not a majority, because CheckCo* wins 13. PACE-2 meets the 0.9 target in 34 of 35 cells; only round-robin does better, at about 80 times the partials. By regime: PACE-2 wins at high parallelism and on Wikimedia; CheckCo* wins at small parallelism and on low-skew Bluesky, where it needs almost no splits; PACE-lazy wins the taxi cells.");
    const stats = [["16 / 35", "cells won by PACE-2", "CheckCo* wins 13: a plurality, not a majority"], ["34 / 35", "cells meeting the 0.9 target", "round-robin meets 35, at ≈ 80× the partials"], ["0.95", "mean SLO attainment", "worst cell 0.89"]];
    stats.forEach(([v, l, d], i) => {
      const y = 2.15 + i * 1.42;
      card(s, 0.67, y, 4.6, 1.28, { fill: i === 0 ? "D7E9F5" : "FFFFFF", line: i === 0 ? "005893" : undefined });
      text(s, v, 0.9, y + 0.12, 2.1, 0.75, { fontSize: 36, bold: true, color: C.accent1, fontFace: "Cambria", valign: "middle" });
      text(s, l, 3.0, y + 0.15, 2.2, 0.6, { fontSize: 14, bold: true, color: C.text2 });
      text(s, d, 0.9, y + 0.88, 4.2, 0.35, { fontSize: 12, color: C.accent6 });
    });
    const regimes = ["W4, P ≥ 16", "W2 wiki", "W4, P ≤ 8", "W3 likes", "W1 taxi"];
    s.addChart(pres.charts.BAR, [
      { name: "PACE-2", labels: regimes, values: [11, 5, 0, 0, 0] },
      { name: "CheckCo*", labels: regimes, values: [1, 1, 8, 3, 0] },
      { name: "PACE-lazy", labels: regimes, values: [0, 1, 0, 0, 3] },
      { name: "D-Choices*", labels: regimes, values: [0, 2, 0, 0, 0] },
    ], {
      ...chartBase, x: 5.55, y: 2.1, w: 7.12, h: 4.3, barDir: "col", barGrouping: "stacked", chartColors: [HEX.blue, HEX.orange, "D94848", "E3A008"],
      showValue: true, dataLabelPosition: "ctr", dataLabelColor: "FFFFFF", dataLabelFormatCode: "0;;;", showLegend: true, legendPos: "b",
      showTitle: true, title: "Cells won, by regime (35 fresh cells)", valAxisMinVal: 0, valAxisMaxVal: 12, valAxisMajorUnit: 2, barGapWidthPct: 55,
    });
    caption(s, "W1–W3 real, W4 synthetic. Latency simulated. * = provisional reimplementation. Ablation and per-dataset plots: paper and dashboard.", 6.6);
  }

  // ===================================================== RESULT 2: new-tier benchmark (T11)
  {
    const s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Evaluation and results" });
    s.addText("Result 2: New Benchmark with More Seeds and New Recordings", { placeholder: "title" });
    s.addNotes("A second, larger check, declared before running: five seeds on 14 new synthetic cells (skew, uneven cost and tight-SLO variants), unused taxi days, and newly recorded Wikimedia and Bluesky streams. PACE-2 leads on the recorded streams, ties CheckCo* on synthetic data and trails PACE-lazy on taxi data. It never wins a majority in any group, but it meets the target in more cells than any splitter. Shared wins are exact ties under the declared tie rule.");
    const groups = ["Synthetic W4 (14 cells)", "Taxi W1 (9 cells)", "New W2/W3 (12 cells)"];
    s.addChart(pres.charts.BAR, [
      { name: "PACE-2", labels: groups, values: [5, 4, 4] },
      { name: "CheckCo*", labels: groups, values: [5, 0, 3] },
      { name: "PACE-lazy", labels: groups, values: [1, 5, 2] },
      { name: "PACE", labels: groups, values: [0, 0, 1] },
      { name: "Shuffle (B3)", labels: groups, values: [1, 0, 0] },
    ], {
      ...chartBase, x: 0.67, y: 2.1, w: 7.4, h: 4.3, barDir: "col", chartColors: [HEX.blue, HEX.orange, "D94848", "6B7280", "3F8F2F"],
      showValue: true, dataLabelPosition: "outEnd", dataLabelFormatCode: "0;;;", showLegend: true, legendPos: "b",
      showTitle: true, title: "Outright wins per group (plus 2 shared wins each in synthetic)", valAxisMinVal: 0, valAxisMaxVal: 6, valAxisMajorUnit: 1, barGapWidthPct: 40,
    });
    const pts = [
      ["trophy", C.accent4, "Leads on new recordings", "4 of 12 cells; meets 0.9 in 10 of 12 (CheckCo*: 3 of 12)"],
      ["scale", C.accent1, "Ties CheckCo* on synthetic", "5 + 2 shared each; PACE-2 meets 0.9 in 10 of 14, CheckCo* in 5"],
      ["warn", C.accent3, "Trails PACE-lazy on taxi", "4 vs 5 wins; PACE-2 meets 0.9 in all 9 cells"],
    ];
    pts.forEach(([ic, col, h, d], i) => {
      const y = 2.15 + i * 1.4;
      card(s, 8.3, y, 4.37, 1.25, { fill: "FFFFFF" });
      iconCircle(s, ic, 8.48, y + 0.3, 0.5, col);
      text(s, h, 9.15, y + 0.12, 3.4, 0.35, { fontSize: 14.5, bold: true, color: C.text2 });
      text(s, d, 9.15, y + 0.5, 3.4, 0.7, { fontSize: 12.5 });
    });
    caption(s, "Declared before running; 5 seeds synthetic, 3 seeds real. Three tight-SLO synthetic cells are infeasible for every policy.", 6.6);
  }

  // ===================================================== RESULT 3: drift recovery
  {
    const s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Evaluation and results" });
    s.addText("Result 3: Recovering When the Hot Keys Change", { placeholder: "title" });
    s.addNotes("We switch the hot set mid-run and count the 10-second windows whose p99 stays above the target afterwards. PACE-2 recovers in 2 windows at both 8 and 32 workers, because escalation spreads a newly hot key inside the same window. The original PACE and CheckCo* wait for the next plan and stay over the target for 5 to 19 windows. Round-robin never goes over, but at 8 to 94 times PACE-2's partials. Synthetic data.");
    s.addImage({ path: "../../paper/figures/t11_drift_recovery_w4synthetic.png", x: 0.67, y: 2.1, w: 7.6, h: 4.17, altText: "p99 over time around a hot-set change for PACE-2, PACE, CheckCo*, Shuffle and Hash" });
    const rows = [["Policy", "P = 8", "P = 32"], ["PACE-2", "2", "2"], ["PACE", "6", "18"], ["CheckCo*", "5", "19"], ["Shuffle (B3)", "0", "0"], ["Hash (B1)", "60", "60"]];
    const hd = rows[0].map((h) => ({ text: h, options: { bold: true, color: "FFFFFF", fill: { color: HEX.navy } } }));
    const body = rows.slice(1).map((r, i) => r.map((c) => ({ text: c, options: i === 0 ? { bold: true, color: HEX.navy, fill: { color: "D7E9F5" } } : { fill: { color: i % 2 ? "F5F9FC" : "FFFFFF" } } })));
    text(s, "Windows above the target after the change (10 runs)", 8.55, 2.1, 4.1, 0.6, { fontSize: 14, bold: true, color: C.text2 });
    s.addTable([hd, ...body], { x: 8.55, y: 2.75, w: 4.1, colW: [1.9, 1.1, 1.1], fontSize: 13, fontFace: "Calibri", color: HEX.text, border: { type: "solid", pt: 0.5, color: "D1D5DB" }, margin: [3, 6, 3, 6], rowH: 0.4, align: "center" });
    band(s, "Escalation (E) spreads a newly hot key inside the window: PACE-2 recovers in 2 windows; plan-only policies need 5–19.", 6.42);
  }

  // ===================================================== RESULT 4: measured in Flink (T09)
  {
    const s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Evaluation and results" });
    s.addText("Result 4: Measured in a Real Flink Job", { placeholder: "title" });
    s.addNotes("To check that the simulator's story holds in a real engine, we ran hash, round-robin and PACE-2 in a local Flink MiniCluster: per-record routing in Java, the plan replayed from the simulator, three runs each. PACE-2 gives the highest throughput on both traces and the lowest p99 at a high input rate, with about the partials of hashing on W4 rather than round-robin's. This is one 4-core machine, not a cluster, so the absolute numbers are small-scale.");
    const rows = [
      ["Workload", "Policy", "Max throughput (rec/s)", "p99 at high rate (ms)", "Partials"],
      ["W4 synthetic", "Hash (B1)", "77k", "3,801", "172k"],
      ["W4 synthetic", "Shuffle (B3)", "101k", "1,454", "261k"],
      ["W4 synthetic", "PACE-2", "105k", "816", "173k"],
      ["W2 wiki", "Hash (B1)", "93k", "4,484", "7.9k"],
      ["W2 wiki", "Shuffle (B3)", "139k", "708", "23.6k"],
      ["W2 wiki", "PACE-2", "141k", "610", "8.4k"],
    ];
    const hd = rows[0].map((h) => ({ text: h, options: { bold: true, color: "FFFFFF", fill: { color: HEX.navy } } }));
    const body = rows.slice(1).map((r) => r.map((c) => ({ text: c, options: r[1] === "PACE-2" ? { bold: true, color: HEX.navy, fill: { color: "D7E9F5" } } : { fill: { color: "FFFFFF" } } })));
    s.addTable([hd, ...body], { x: 0.67, y: 2.15, w: 7.6, colW: [1.6, 1.5, 1.6, 1.6, 1.3], fontSize: 13, fontFace: "Calibri", color: HEX.text, border: { type: "solid", pt: 0.5, color: "D1D5DB" }, margin: [3, 6, 3, 6], rowH: 0.48, align: "center" });
    const pts = [
      ["bolt", "Highest throughput", "+37 % over hash on W4, +52 % on W2"],
      ["gauge", "Lowest p99 under load", "W4 at 90k rec/s: 816 ms vs 3,801 (hash) and 1,454 (shuffle)"],
      ["layers", "Few extra partials", "W4: about hash's count; shuffle needs 51 % more"],
    ];
    pts.forEach(([ic, h, d], i) => {
      const y = 2.15 + i * 1.3;
      card(s, 8.55, y, 4.12, 1.15, { fill: "FFFFFF" });
      iconCircle(s, ic, 8.72, y + 0.3, 0.5, C.accent4);
      text(s, h, 9.4, y + 0.12, 3.15, 0.35, { fontSize: 14.5, bold: true, color: C.text2 });
      text(s, d, 9.4, y + 0.48, 3.15, 0.65, { fontSize: 12.5 });
    });
    caption(s, "Flink 1.20 MiniCluster, one 4-core machine, 3 runs each; p99 at 90k (W4) and 130k (W2) rec/s. Exact output checked on every run.", 6.2);
  }

  // ===================================================== CORRECTNESS + EXACT CHECK (T12)
  {
    const s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Evaluation and results" });
    s.addText("Correctness and Distance from the Optimal Plan", { placeholder: "title" });
    s.addNotes("Four correctness checks pass: the two-stage Flink result equals single-stage, the simulator's routing matches Flink to under 1 % per worker, the Python and Java planners agree on 300 random cases, and the Java PACE-2 router passes 120 golden cases. Then we solved the planning problem exactly with an integer program on 1,620 small instances. PACE's plans use about 3.3 more extra pieces than the optimum on average, roughly four times the minimum; they are exactly optimal for PACE's own piece-count rule, so the gap comes from that rule, not the placement. PACE-lazy matches the optimum in almost every instance it solves but goes over the cap in 186.");
    const tiles = [["Exact", "two-stage Flink = single-stage for count, sum, HLL", "check"], ["< 1 %", "mean per-worker routing gap, simulator vs Flink", "server"], ["300 + 120", "planner cases agree (Python/Java) · router golden cases", "code"]];
    tiles.forEach(([v, d, ic], i) => {
      const x = 0.67 + i * 4.07;
      card(s, x, 2.1, 3.86, 1.2, { fill: "FFFFFF" });
      iconCircle(s, ic, x + 0.2, 2.42, 0.55, C.accent4);
      text(s, v, x + 0.95, 2.18, 2.8, 0.5, { fontSize: 24, bold: true, color: C.accent4, fontFace: "Cambria" });
      text(s, d, x + 0.95, 2.7, 2.8, 0.55, { fontSize: 12, color: C.accent6 });
    });
    card(s, 0.67, 3.55, 12.0, 2.55, { fill: "D7E9F5", line: "005893" });
    iconCircle(s, "target", 0.9, 3.78, 0.55);
    text(s, "Exact optimum (integer program) on 1,620 small instances", 1.65, 3.82, 10.5, 0.4, { fontSize: 17, bold: true, color: C.text2 });
    const big = [["3.3", "more extra pieces than the optimum on average (median ≈ 4× the minimum)"], ["0", "extra pieces vs the optimum under PACE's own piece-count rule"], ["186", "instances where PACE-lazy goes over the cap"]];
    big.forEach(([v, d], i) => {
      const x = 0.95 + i * 3.95;
      text(s, v, x, 4.4, 1.2, 0.8, { fontSize: 40, bold: true, color: C.accent1, fontFace: "Cambria", valign: "middle" });
      text(s, d, x + 1.25, 4.45, 2.5, 1.4, { fontSize: 13.5 });
    });
    band(s, "The gap to the optimum comes from the piece-count rule, not placement: a concrete fix for the small-P losses to CheckCo*.", 6.42);
  }

  // ===================================================== OUTCOMES + LIMITATIONS
  pres.addSection({ title: "Outcomes" }); SECTIONS["Outcomes"] = true;
  {
    const s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Outcomes" });
    s.addText("Outcomes, Limitations and Next Steps", { placeholder: "title" });
    s.addNotes("Deliverables: the algorithm in Python and Java, a Flink testbed with exact two-stage aggregation, the simulator, three recorded real workloads, an 8-page paper and the dashboard. Limitations, stated openly: most latency is simulated, the Flink measurements are on one machine, the baselines are our reimplementations, PACE-2 was designed after earlier losses, and real per-key cost was not measured. An adaptive-margin variant (T10) was tested and not adopted. Next: fix the piece-count rule, run on a cluster, add Sa-Stream and Pd-Stream.");
    card(s, 0.67, 2.15, 3.85, 3.95, { fill: "FFFFFF" });
    iconCircle(s, "trophy", 0.9, 2.35, 0.5, C.accent4);
    text(s, "Delivered", 1.55, 2.42, 2.8, 0.4, { fontSize: 18, bold: true, color: C.text2 });
    text(s, bullets(["PACE and PACE-2 (Python + Java)", "Flink testbed, exact two-stage merge", "Simulator with 11 partitioners", "3 recorded real workloads", "8-page IEEE paper", "Interactive dashboard"], { space: 7 }), 0.9, 3.0, 3.5, 3.0, { fontSize: 14 });
    card(s, 4.74, 2.15, 3.85, 3.95);
    iconCircle(s, "warn", 4.97, 2.35, 0.5, C.accent3);
    text(s, "Limitations", 5.62, 2.42, 2.8, 0.4, { fontSize: 18, bold: true, color: C.text2 });
    text(s, bullets(["Most latency simulated; Flink runs on one machine", "Starred baselines are our reimplementations", "PACE-2 designed after earlier losses (tested only on fresh data)", "Real per-key cost not measured", "Adaptive margin (T10) tested, not adopted"], { space: 7 }), 4.97, 3.0, 3.5, 3.0, { fontSize: 14 });
    card(s, 8.81, 2.15, 3.86, 3.95, { fill: "FFFFFF" });
    iconCircle(s, "bolt", 9.04, 2.35, 0.5);
    text(s, "Next steps", 9.69, 2.42, 2.8, 0.4, { fontSize: 18, bold: true, color: C.text2 });
    text(s, bullets(["Fix the piece-count rule (gap to optimum)", "Closed-loop PACE-2 on a Flink cluster", "Reimplement Sa-Stream and Pd-Stream", "Measure real per-key cost"], { space: 7 }), 9.04, 3.0, 3.45, 3.0, { fontSize: 14 });
    band(s, "Finding: PACE-2 meets the latency target in more cells than any other splitter and wins the most, but never a majority.", 6.3, 0.6);
  }

  // ===================================================== REFERENCES (one slide)
  pres.addSection({ title: "References" }); SECTIONS["References"] = true;
  const refs = [
    "[1] M. A. U. Nasir et al., “The power of both choices,” ICDE, 2015.",
    "[2] M. A. U. Nasir et al., “When two choices are not enough,” ICDE, 2016.",
    "[3] N. R. Katsipoulakis et al., “A holistic view of stream partitioning costs,” PVLDB 10(11), 2017.",
    "[4] E. Zapridou et al., “Dalton: Learned partitioning for distributed data streams,” PVLDB 16(3), 2022.",
    "[5] S. Chen et al., “FlexSP: (1+β)-choice based flexible stream partitioning,” ICPP, 2024.",
    "[6] Sun et al., “Skewness-aware stream partitioning (Sa-Stream),” IEEE TSC 19(4), 2026.",
    "[7] Sun et al., “A popularity-aware discriminative grouping strategy (Pd-Stream),” IEEE TMC 25(6), 2026.",
    "[8] M. A. U. Nasir, R. Sadraei, “CheckCo: Checkpoint-coordinated load balancing for skewed event streams,” arXiv:2611.22476, 2026.",
    "[9] M. Hoffmann et al., “Megaphone: Latency-conscious state migration,” PVLDB 12(9), 2019.",
    "[10] R. Gu et al., “Meces: Latency-efficient rescaling via prioritized state migration,” USENIX ATC, 2022.",
    "[11] Y. Zhang et al., “Fugue: Online elasticity for distributed stateful stream processing,” PVLDB 19(11), 2026.",
    "[12] D. V. Lindley, “The theory of queues with a single server,” Proc. Cambridge Phil. Soc., 1952.",
    "[13] R. L. Graham, “Bounds on multiprocessing timing anomalies,” SIAM J. Appl. Math., 1969.",
    "[14] Apache Flink docs, “Performance tuning: local-global and split-distinct aggregation.”",
    "[15] Data: NYC TLC Trip Records; Wikimedia EventStreams; Bluesky Jetstream.",
  ];
  {
    const s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "References" });
    s.addText("Key References", { placeholder: "title" });
    const col = (r, x) => text(s, r.map((t, i) => ({ text: t, options: { breakLine: i < r.length - 1, paraSpaceAfter: 6 } })), x, 2.1, 5.85, 4.8, { fontSize: 12.5 });
    col(refs.slice(0, 8), 0.67); col(refs.slice(8), 6.82);
    s.addNotes("The full bibliography (30 entries, verified) is in the paper.");
  }

  await pres.writeFile({ fileName: "PACE_final_review.pptx" });
  await applyTheme("PACE_final_review.pptx", THEME);
  console.log("written");
}
main().catch((e) => { console.error(e); process.exit(1); });
