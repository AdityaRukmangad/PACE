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
    s.addText("PACE: SLO-driven, cost-aware key splitting. Built, evaluated, and checked on fresh data", { placeholder: "sub" });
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

  // ===================================================== 4-7 LITERATURE (kept, lightly updated)
  const lit = [
    ["Literature Review I: Foundations (2014–2017)", [
      ["2014", "Gedik, VLDB Journal", "Partitioning functions for stateful data parallelism: balance load and limit migration", "Static model; predates modern engines"],
      ["2015", "PKG, Nasir et al., ICDE", "Power of two choices + key splitting; merged into Apache Storm", "Two choices break down at high skew and large clusters"],
      ["2016", "D-/W-Choices, ICDE", "SpaceSaving finds heavy hitters; they get d ≥ 2 (or all) workers", "Reactive; many partial results per hot key"],
      ["2017", "Holistic partitioning, VLDB", "Joint model of tuple imbalance and aggregation cost", "No drift in key popularity"],
      ["2017", "Consistent Grouping", "Routes by worker capacity on mixed-speed clusters", "Needs known capacities"],
      ["2017–21", "PStream, IEEE TC", "Popularity-aware: shuffle hot keys, hash cold keys", "Shuffling hot keys duplicates their state"],
    ], "Takeaway: splitting hot keys works. The open questions are how many splits, when, and at what merge cost.",
      "PKG and D-/W-Choices are baselines in our study (reimplemented, marked with a star). Holistic partitioning already put aggregation cost into the model, so we do not claim cost-awareness as new."],
    ["Literature Review II: Adaptivity (2018–2023)", [
      ["2018", "FISH (arXiv)", "Detects recent hot keys in time-evolving streams", "Reactive: acts after skew appears"],
      ["2019", "Megaphone, VLDB", "Fine-grained live state migration", "A migration mechanism, not a routing policy"],
      ["2020", "Rhino, SIGMOD", "Proactive state migration via replication", "Pays replication cost continuously"],
      ["2021", "KIP dynamic repartitioning", "Key Isolator Partitioner for Spark and Flink", "Repartitioning is heavier than splitting"],
      ["2022", "Meces, USENIX ATC", "Migrates hot-key state first during rescaling", "Rescaling, not skew routing"],
      ["2023", "Dalton, VLDB", "RL partitioner with partial + final aggregation cost model", "Learning overhead; no latency target"],
      ["2023", "Aj-Stream, FGCS", "GRU forecasts key frequencies to rebalance joins", "Joins only, not aggregation"],
    ], "Takeaway: systems became adaptive, but mostly react after skew appears. Forecasting exists only for joins.",
      "Megaphone, Rhino and Meces solve how to move state. PACE sidesteps migration: routing changes only at window boundaries and two-stage aggregation stays exact. Dalton was dropped from our baselines (porting cost), as the proposal allowed."],
    ["Literature Review III: Recent Work (2024–2025)", [
      ["2024", "FlexSP, ICPP", "(1+β)-choice: split only a fraction β of keys; 17-node Flink", "Balances tuple counts, not processing time"],
      ["2024", "FlexD, CCF THPC", "Hash cold keys, split hot keys progressively", "Synthetic Zipf evaluation"],
      ["2025", "SH-Stream, J. Supercomputing", "Scores high-frequency keys, then splits them", "Own testbed; no industry baseline"],
      ["2025", "CAG (SSRN preprint)", "Deterministic grouping aware of aggregation cost", "Not yet peer-reviewed"],
      ["2025", "Cuckoo Heavy Keeper, VLDB", "Faster, more accurate heavy-hitter detection", "Detection only; no partitioning"],
      ["2025", "Flink 2.0 disaggregated state, VLDB", "Decouples compute from state", "Changes migration cost, not routing"],
    ], "Takeaway: the 2024–25 frontier is cheaper, finer splitting, still judged by imbalance and throughput, not latency.",
      "These balance tuple counts. Our E5 experiment shows why that matters: once per-key cost varies, balanced counts no longer mean balanced work."],
    ["Literature Review IV: 2026 Frontier and Industry", [
      ["2026", "Sa-Stream, IEEE TSC", "Predicts key frequencies; adaptive hot-key threshold suppresses needless splits", "Closest work; not reimplemented"],
      ["2026", "Pd-Stream, IEEE TMC", "Popularity-aware grouping: hot and cold keys routed differently", "Closest work; not reimplemented"],
      ["2026", "StreamShield (ByteDance), arXiv", "Production Flink: maps each key to a bounded set of tasks", "Only where limited data loss is tolerable"],
      ["2026", "CheckCo, arXiv", "Splits only keys above a worker's mean load, re-planned at checkpoints", "Datasets not public; our strongest rival"],
      ["2026", "Fugue, VLDB", "Online elasticity: background state transfer", "Elasticity, not routing"],
      ["Current", "Flink SQL tuning (industry)", "Local-global two-phase and split-distinct aggregation", "Never compared with academic schemes"],
    ], "Takeaway: industry now splits hot keys too; CheckCo became our strongest baseline and wins at small scale.",
      "Sa-Stream and Pd-Stream are the closest published work; we have not reimplemented them. CheckCo was reimplemented from its published summary (CheckCo*, provisional) and turned out to be the strongest rival: it wins 13 of 35 fresh cells."],
  ];
  for (const [title, rows, take, notes] of lit) {
    const s = slide("Literature review", title, notes);
    table(s, [["Year", "Work (venue)", "Core idea", "Limitation for our setting"], ...rows], { colW: [0.9, 2.6, 4.6, 3.9], fontSize: 12, rowH: 0.5 });
    band(s, take);
  }

  // ===================================================== 8 SYNTHESIS
  {
    const s = slide("Literature review", "Literature Synthesis: What Each Work Covers", "Updated from the proposal: the last row is now what we delivered, not a plan. Forecasting was tried and did not beat EWMA (gate G2), so that cell is marked tried. Cost-weighting is tested on synthetic cost only, since real per-key cost was not measured (gate G1).");
    const D = "●", P = "partial";
    const rows = [
      ["PKG (2015)", D, "", "", "", "", ""],
      ["D-Choices (2016)", D, P, "", "", "", ""],
      ["Holistic (2017)", D, D, "", "", "", ""],
      ["Dalton (2023)", D, D, "", "", "", ""],
      ["FlexSP (2024)", D, D, "", "", "", ""],
      ["FlexD (2024)", D, D, P, "", "", ""],
      ["CheckCo (2026)", D, P, "", "", "", ""],
    ];
    const hl = (t) => ({ text: t, options: { bold: true, color: HEX.navy, fill: { color: "D7E9F5" } } });
    const last = ["PACE (this project, delivered)", D, D, "tried: no gain", "● synthetic cost", D, D].map(hl);
    table(s, [["Work", "Splits keys", "Merge cost", "Predicts keys", "Tuple cost", "p99 target", "vs Flink fixes"], ...rows, last],
      { colW: [3.3, 1.4, 1.4, 1.6, 1.7, 1.3, 1.3], fontSize: 12, rowH: 0.42 });
    band(s, "● reported · partial = a partial form · blank = not seen. PACE covers the p99 target and the comparison with Flink's own fixes.", 6.25, 0.55);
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
      ["flask", "An open comparative study", "G1–G3: 11 partitioners, 3 real traces + synthetic, Flink-checked routing"],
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

  // ===================================================== 10 SCENARIOS
  {
    const s = slide("Problem", "Scenarios and Applications", "Same scenarios as the proposal. The three real ones are now our recorded workloads W1–W3; W4 is a synthetic Zipf generator used for controlled sweeps.");
    const items = [
      ["car", "Ride-hailing demand", "Busy zones and rush hours dominate trip counts (W1: 2 months of NYC TLC trips)", true],
      ["wiki", "Edit monitoring", "A few wikis and bots dominate edits (W2: Wikimedia recordings, 2 h and 24 h)", true],
      ["hashtag", "Social trends", "One viral post can swamp a worker (W3: Bluesky likes and hashtags)", true],
      ["cart", "Flash sales", "One product takes most clicks for an hour", false],
      ["iot", "IoT fleets", "A few chatty sensors send most readings", false],
      ["card", "Payments and ad-tech", "A few merchants or campaigns carry most events", false],
    ];
    items.forEach(([ic, h, d, hot], i) => {
      const x = 0.67 + (i % 3) * 4.07, y = 2.15 + Math.floor(i / 3) * 2.05;
      card(s, x, y, 3.86, 1.85, { fill: hot ? "D7E9F5" : undefined, line: hot ? "005893" : undefined });
      iconCircle(s, ic, x + 0.25, y + 0.25, 0.55, hot ? C.accent1 : C.accent2);
      text(s, h, x + 0.95, y + 0.33, 2.8, 0.4, { fontSize: 16, bold: true, color: C.text2 });
      text(s, d, x + 0.25, y + 0.95, 3.4, 0.8, { fontSize: 13.5 });
    });
    band(s, "Shared pattern: skewed keys, a hot set that shifts, stateful per-key aggregation. Highlighted cards are our test workloads.");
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

  // ===================================================== 12 OBJECTIVES
  {
    const s = slide("Problem", "Objectives and Outcome", "Each objective from the proposal with its outcome. Two changed: latency is measured in a simulator whose routing is validated against Flink, not on a Flink cluster, so the throughput target was replaced by SLO attainment. We report this rather than hide it.");
    const rows = [
      ["Build an open testbed with swappable partitioners", "11 partitioners in the simulator; hash, round-robin, PKG and planned routing run in Flink", "Met", HEX.green],
      ["Test on replayed real traces", "2 months NYC TLC, 2 h + 24 h Wikimedia and Bluesky, plus synthetic W4", "Met", HEX.green],
      ["Beat hash routing under skew", "Hash meets the target in 2 of 35 fresh cells; PACE-2 in 34 of 35 (simulated latency)", "Met, metric changed", HEX.orange],
      ["Fewer splits than always-split baselines at the same p99", "≈1 % of D-Choices*/PKG extra partials (W4); 15 % on NYC trips. Not vs CheckCo*", "Partly met", HEX.orange],
      ["Exact, reproducible, open", "Two-stage Flink job exact for count, sum, HLL; code, configs and seeds in the repo", "Met", HEX.green],
    ];
    rows.forEach(([o, r, st, col], i) => {
      const y = 2.15 + i * 0.84;
      card(s, 0.67, y, 12.0, 0.72, { fill: i % 2 ? "FFFFFF" : undefined });
      s.addShape(pres.shapes.OVAL, { x: 0.85, y: y + 0.16, w: 0.4, h: 0.4, fill: { color: C.text2 }, line: { color: C.text2 }, objectName: "num" + i });
      text(s, String(i + 1), 0.85, y + 0.16, 0.4, 0.4, { fontSize: 13, bold: true, color: C.background1, align: "center", valign: "middle" });
      text(s, o, 1.45, y + 0.08, 4.1, 0.6, { fontSize: 14, bold: true, color: C.text2, valign: "middle" });
      text(s, r, 5.6, y + 0.08, 5.0, 0.6, { fontSize: 12.5, valign: "middle" });
      s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: 10.75, y: y + 0.15, w: 1.75, h: 0.42, rectRadius: 0.2, fill: { color: col }, line: { color: col }, objectName: "status" + i });
      text(s, st, 10.75, y + 0.15, 1.75, 0.42, { fontSize: 12, bold: true, color: C.background1, align: "center", valign: "middle" });
    });
    caption(s, "Status against the targets fixed in the proposal. Latency is from the trace-driven simulator; Flink checks correctness and routing.", 6.45);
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
    text(s, "Exactness check vs single-stage · routing fidelity vs simulator", 7.0, 5.35, 5.5, 0.4, { fontSize: 12.5, italic: true, color: C.text2 });
    arrow(3.6, 3.58, 3.6, 3.85); arrow(9.7, 3.58, 9.7, 3.85);
    box(0.67, 6.12, 3.9, 0.62, "Results (Parquet, aggregates)", null, "FFFFFF");
    box(4.72, 6.12, 3.9, 0.62, "Paper figures + statistics", null, "FFFFFF");
    box(8.77, 6.12, 3.9, 0.62, "Interactive dashboard (Next.js)", null, "FFFFFF");
  }

  // ===================================================== 14 POLICIES
  {
    const s = slide("Methodology", "Methodology: Eleven Partitioners Compared", "Industry defaults, literature baselines and our designs, all scored identically. Starred baselines are reimplemented from their papers and are provisional. Dalton was dropped, as the proposal allowed; Sa-Stream and Pd-Stream are not reimplemented.");
    const ours = (t) => ({ text: t, options: { bold: true, color: HEX.blue, fill: { color: "EEF6FC" } } });
    const rows = [
      ["B1", "Hash keyBy", "Industry default", "One worker per key"],
      ["B2", "Local-global aggregation", "Industry fix (upper bound)", "Pre-aggregate upstream; excluded from scoring"],
      ["B3", "Shuffle (round-robin) + merge", "Balance bound", "Every key on every worker"],
      ["B4", "Static salting", "Industry fix", "Fixed list of hot keys, fixed salt"],
      ["L1", "PKG (2015)", "Literature", "Two choices for every key"],
      ["L2", "D-Choices* / W-Choices* (2016)", "Literature", "Heavy hitters get d or all workers"],
      ["L3", "CheckCo* (2026)", "Literature", "Splits keys above mean worker load"],
      ...[["A1", "PACE", "Ours", "SLO-driven, cost-weighted plan per window"],
        ["A2", "PACE-lazy", "Ours (variant)", "Starts from the fewest pieces, repairs overloads"],
        ["A3", "PACE-2 (frozen)", "Ours (revision)", "PACE + holder choice, drain-aware plan, escalation"]].map((r) => r.map(ours)),
    ];
    table(s, [["ID", "Policy", "Type", "How hot keys are handled"], ...rows], { colW: [0.8, 3.6, 2.8, 4.8], fontSize: 12.5, rowH: 0.4 });
    caption(s, "* = reimplemented from published descriptions; provisional. All split-based policies share the same two-stage merge.", 6.75);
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
    caption(s, "Frozen settings: drain 1.0, escalate 1.0, balance on, pooled margin on, setpoint 0.9. The ablation on slide 23 removes each change in turn.", 6.5);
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
      "35 fresh cells, P = 4–64",
    ], { space: 8 }), 9.04, 3.05, 3.45, 2.9, { fontSize: 14 });
    band(s, "Experiments E0–E7: Flink fidelity, skew × scale grid, drift, uneven cost, SLO sweep, ablation · paired tests over seeds", 6.0, 0.5);
  }

  // ===================================================== 19 RESULT headline
  {
    const s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Evaluation and results" });
    s.addText("Result: PACE-2 Wins the Most Cells on Fresh Data", { placeholder: "title" });
    s.addNotes("On data never used for design or tuning, frozen PACE-2 wins 16 of 35 cells under the pre-registered rule. That is the most of any policy, but not a majority: CheckCo* wins 13. PACE-2 meets the 0.9 target in 34 of 35 cells, more than any other policy except round-robin, which needs about 80 times the partials.");
    const stats = [["16 / 35", "cells won by PACE-2", "most of any policy (plurality, not a majority)"], ["34 / 35", "cells meeting the 0.9 target", "only round-robin does better (35), at 80× the partials"], ["0.95", "mean SLO attainment", "worst cell 0.89"]];
    stats.forEach(([v, l, d], i) => {
      const y = 2.15 + i * 1.42;
      card(s, 0.67, y, 4.6, 1.28, { fill: i === 0 ? "D7E9F5" : "FFFFFF", line: i === 0 ? "005893" : undefined });
      text(s, v, 0.9, y + 0.12, 2.1, 0.75, { fontSize: 36, bold: true, color: C.accent1, fontFace: "Cambria", valign: "middle" });
      text(s, l, 3.0, y + 0.15, 2.2, 0.5, { fontSize: 14, bold: true, color: C.text2 });
      text(s, d, 0.9, y + 0.88, 4.2, 0.35, { fontSize: 11.5, color: C.accent6 });
    });
    const pol = ["PACE-2", "CheckCo*", "PACE-lazy", "D-Choices*", "Shuffle (B3)", "W-Choices*", "PKG", "PACE", "Hash (B1)", "Salting (B4)"];
    const wins = [16, 13, 4, 2, 0, 0, 0, 0, 0, 0];
    s.addChart(pres.charts.BAR, [{ name: "Cells won", labels: pol, values: wins }], {
      ...chartBase, x: 5.55, y: 2.15, w: 7.12, h: 4.2, barDir: "bar", catAxisOrientation: "maxMin",
      chartColors: [HEX.blue, HEX.orange, "D94848", "E3A008", "9CA3AF", "9CA3AF", "9CA3AF", "9CA3AF", "9CA3AF", "9CA3AF"],
      showValue: true, dataLabelPosition: "outEnd", showLegend: false, showTitle: true, title: "Cells won under the pre-registered rule (35 fresh cells)",
      valAxisMinVal: 0, valAxisMaxVal: 18, valAxisMajorUnit: 5, barGapWidthPct: 45,
    });
    caption(s, "Fresh data: W1–W3 real, W4 synthetic. Latency simulated. * = provisional reimplementation.", 6.55);
  }

  // ===================================================== 20 WHERE IT WINS / LOSES
  {
    const s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Evaluation and results" });
    s.addText("Result: Where PACE-2 Wins and Where It Loses", { placeholder: "title" });
    s.addNotes("PACE-2 dominates at high parallelism on the synthetic grid and wins most Wikimedia cells. It loses all small-parallelism synthetic cells and the low-skew Bluesky cells to CheckCo*, which there needs to split almost nothing. PACE-lazy takes the taxi cells. We report these losses.");
    const regimes = ["W4, P ≥ 16", "W2 wiki", "W4, P ≤ 8", "W3 likes", "W1 taxi"];
    const data = [
      { name: "PACE-2", labels: regimes, values: [11, 5, 0, 0, 0] },
      { name: "CheckCo*", labels: regimes, values: [1, 1, 8, 3, 0] },
      { name: "PACE-lazy", labels: regimes, values: [0, 1, 0, 0, 3] },
      { name: "D-Choices*", labels: regimes, values: [0, 2, 0, 0, 0] },
    ];
    s.addChart(pres.charts.BAR, data, {
      ...chartBase, x: 0.67, y: 2.1, w: 7.3, h: 4.6, barDir: "col", barGrouping: "stacked", chartColors: [HEX.blue, HEX.orange, "D94848", "E3A008"],
      showValue: true, dataLabelPosition: "ctr", dataLabelColor: "FFFFFF", dataLabelFormatCode: "0;;;", showLegend: true, legendPos: "b",
      showTitle: true, title: "Cells won, by regime", valAxisMinVal: 0, valAxisMaxVal: 12, valAxisMajorUnit: 2, barGapWidthPct: 55,
    });
    const notes = [
      ["trophy", C.accent4, "Wins", "W4 at P ≥ 16: 11 of 12 cells, with 100–200 extra partials where no other splitter reaches 0.9"],
      ["trophy", C.accent4, "Wins", "Wikimedia day: 5 of 9 cells"],
      ["warn", C.accent3, "Loses", "W4 at P ≤ 8 and low-skew Bluesky: CheckCo* needs almost no splits there"],
      ["warn", C.accent3, "Loses", "NYC taxi cells: PACE-lazy is cheaper"],
    ];
    notes.forEach(([ic, col, h, d], i) => {
      const y = 2.15 + i * 1.12;
      card(s, 8.2, y, 4.47, 1.0, { fill: "FFFFFF" });
      iconCircle(s, ic, 8.38, y + 0.25, 0.5, col);
      text(s, h, 9.05, y + 0.08, 3.4, 0.3, { fontSize: 14, bold: true, color: col === C.accent4 ? HEX.green : HEX.red });
      text(s, d, 9.05, y + 0.4, 3.5, 0.6, { fontSize: 12 });
    });
  }

  // ===================================================== 21 COST FRONTIER TABLE
  {
    const s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Evaluation and results" });
    s.addText("Result: Attainment Against Cost", { placeholder: "title" });
    s.addNotes("The trade-off in one table. Round-robin always meets the target but needs thousands of extra partials per window. CheckCo* is cheapest but misses the target in 20 of 35 cells. PACE-2 sits between: it meets the target almost everywhere at about 32 extra partials per window, and is Pareto-optimal in 29 cells.");
    const g = (t) => ({ text: t, options: { color: HEX.green, bold: true } });
    const r = (t) => ({ text: t, options: { color: HEX.red } });
    const p2 = (t) => ({ text: t, options: { bold: true, color: HEX.navy, fill: { color: "D7E9F5" } } });
    const rows = [
      ["PACE-2 (frozen)", "16", "29", "34 / 35", "0.95", "0.89", "32.4"].map(p2),
      ["CheckCo*", "13", "26", r("15 / 35"), "0.76", r("0.00"), g("5.7")],
      ["PACE-lazy", "4", "22", "10 / 35", "0.71", "0.02", "7.8"],
      ["D-Choices*", "2", "18", "19 / 35", "0.68", "0.00", r("336")],
      ["Shuffle (B3)", "0", "25", g("35 / 35"), g("0.98"), g("0.96"), r("2,564")],
      ["W-Choices*", "0", "16", "24 / 35", "0.92", "0.67", r("479")],
      ["PKG", "0", "16", "17 / 35", "0.52", "0.00", "310"],
      ["PACE (original)", "0", "7", "25 / 35", "0.89", "0.64", "68.1"],
      ["Hash (B1)", "0", "21", r("2 / 35"), r("0.18"), "0.00", "0"],
    ].map((row) => row.map((c) => (typeof c === "string" ? { text: c } : c)));
    s.addTable([[..."Policy|Wins|Pareto cells|Cells ≥ 0.9|Mean attainment|Worst cell|Extra partials / window".split("|").map((h) => ({ text: h, options: { bold: true, color: "FFFFFF", fill: { color: HEX.navy } } }))], ...rows], {
      x: 0.67, y: 2.15, w: 12.0, colW: [2.8, 1.1, 1.5, 1.6, 1.8, 1.4, 1.8], fontSize: 13, fontFace: "Calibri", color: HEX.text,
      border: { type: "solid", pt: 0.5, color: "D1D5DB" }, margin: [3, 8, 3, 8], rowH: 0.42, align: "center",
    });
    band(s, "PACE-2: target met in 34 of 35 cells at ≈ 1/80 of round-robin's partials; CheckCo* is cheaper but misses the target in 20 cells.", 6.42);
  }

  // ===================================================== 22 COST + REAL
  {
    const s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Evaluation and results" });
    s.addText("Result: Uneven Cost and Real Traces", { placeholder: "title" });
    s.addNotes("E5 gives keys uneven processing cost. Every count-based baseline balances tuples, so at a cost spread of 0.5 their attainment collapses, while PACE plans on cost and keeps balance. On two months of real NYC trips the original PACE met the target with about 15 % of the extra partials of PKG and D-Choices*. Both are original-PACE results.");
    const cv = ["0", "0.5", "1", "2"];
    s.addChart(pres.charts.LINE, [
      { name: "PACE", labels: cv, values: [0.94, 0.85, 0.74, 0.25] },
      { name: "Shuffle (B3)", labels: cv, values: [0.98, 0.9, 0.81, 0.31] },
      { name: "CheckCo*", labels: cv, values: [0.55, 0.01, 0.0, 0.0] },
    ], {
      ...chartBase, x: 0.67, y: 2.1, w: 6.6, h: 4.2, chartColors: [HEX.blue, "3F8F2F", HEX.orange], lineSize: 2.5, lineDataSymbol: "circle", lineDataSymbolSize: 8,
      showLegend: true, legendPos: "b", showTitle: true, title: "E5: SLO attainment vs per-key cost spread (CV), W4 synthetic, P = 16",
      valAxisMinVal: 0, valAxisMaxVal: 1, valAxisMajorUnit: 0.25, valAxisLabelFormatCode: "0.00", catAxisTitle: "cost coefficient of variation", showCatAxisTitle: true, catAxisTitleFontSize: 11, catAxisTitleColor: HEX.muted,
    });
    const items = [
      ["scale", "Plan on cost, not counts", "At cost CV 0.5, count-based CheckCo*, PKG and D-Choices* fall to ≤ 0.01 attainment; PACE keeps 0.85 at 1/90 of round-robin's partials"],
      ["car", "NYC trips, 2 months (real)", "PACE meets the target with ≈ 15 % of the extra partials of PKG and D-Choices*"],
      ["wiki", "Low-rate Wikimedia (real)", "A per-window plan lost to per-record balancing; holder choice (C) in PACE-2 closed most of the gap"],
    ];
    items.forEach(([ic, h, d], i) => {
      const y = 2.15 + i * 1.42;
      card(s, 7.5, y, 5.17, 1.28, { fill: "FFFFFF" });
      iconCircle(s, ic, 7.7, y + 0.2, 0.5);
      text(s, h, 8.35, y + 0.13, 4.2, 0.35, { fontSize: 14.5, bold: true, color: C.text2 });
      text(s, d, 8.35, y + 0.5, 4.2, 0.75, { fontSize: 12 });
    });
    caption(s, "Original PACE (before the revision). Busy-time imbalance stays at 1.08 for PACE across all cost spreads.", 6.55);
  }

  // ===================================================== 23 ABLATION
  {
    const s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Evaluation and results" });
    s.addText("Result: What Each PACE-2 Change Contributes", { placeholder: "title" });
    s.addNotes("Removing one change at a time, on the fresh data, for analysis only. Placement matters most on synthetic data, escalation on Wikimedia, holder choice on both. The drain-aware plan has no measurable effect. Removing the pooled margin or lowering the setpoint raises attainment slightly but costs 25 to 95 % more partials. On W3 nothing differs. Nothing was changed in the frozen design after this.");
    const labels = ["− C holder choice", "− D drain-aware", "− E escalation", "− P placement", "− M pooled margin", "setpoint 0.8"];
    s.addChart(pres.charts.BAR, [
      { name: "W4 synthetic", labels, values: [-0.027, -0.001, -0.032, -0.048, 0.007, 0.016] },
      { name: "W2 wiki", labels, values: [-0.021, -0.005, -0.048, -0.001, 0.004, 0.0] },
    ], {
      ...chartBase, x: 0.67, y: 2.1, w: 7.6, h: 4.3, barDir: "bar", catAxisOrientation: "maxMin", chartColors: [HEX.blue, HEX.orange],
      showValue: true, dataLabelPosition: "outEnd", dataLabelFormatCode: "+0.000;−0.000;0", dataLabelFontSize: 10, showLegend: true, legendPos: "b",
      showTitle: true, title: "Change in mean SLO attainment vs frozen PACE-2", catAxisLabelPos: "low", valAxisMinVal: -0.06, valAxisMaxVal: 0.03, valAxisMajorUnit: 0.02, valAxisLabelFormatCode: "0.00", barGapWidthPct: 40,
    });
    const pts = [
      ["P and E matter most", "−P: −0.048 on W4 (cells meeting 0.9 drop from 20 to 9). −E: −0.048 on W2"],
      ["C helps on both", "−0.027 (W4) and −0.021 (W2), both p < 0.01"],
      ["D does nothing measurable", "−0.001 on W4 (p = 0.97)"],
      ["M and setpoint trade cost", "+0.007 / +0.016 attainment for +25 % / +95 % partials"],
    ];
    pts.forEach(([h, d], i) => {
      const y = 2.15 + i * 1.05;
      card(s, 8.5, y, 4.17, 0.92, { fill: "FFFFFF" });
      text(s, h, 8.7, y + 0.08, 3.8, 0.32, { fontSize: 14, bold: true, color: C.text2 });
      text(s, d, 8.7, y + 0.42, 3.85, 0.5, { fontSize: 12 });
    });
    caption(s, "Paired over (cell, seed) runs; Wilcoxon signed-rank. W3 shows no differences. Analysis only: the frozen design was not changed.", 6.55);
  }

  // ===================================================== 24 CORRECTNESS & GATES
  {
    const s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Evaluation and results" });
    s.addText("Correctness, Fidelity and Pre-Registered Gates", { placeholder: "title" });
    s.addNotes("The Flink job is exact under every routing we tested, and the simulator's per-worker routing matches Flink: the mean per-worker difference stays under 1 % for every policy and P (worst single window 11.7 %, PKG at P = 8). We fixed five go/no-go gates before the study. Two pass, one is not measured, one fails and one passes only against two of three rivals. A failed gate is reported, not dropped.");
    const tiles = [["Exact", "two-stage Flink result = single-stage for count, sum, HLL", "check"], ["< 1 %", "mean per-worker routing difference, simulator vs Flink (worst window 11.7 %)", "server"], ["300 / 300", "Python and Java planners agree bit-for-bit", "code"]];
    tiles.forEach(([v, d, ic], i) => {
      const x = 0.67 + i * 4.07;
      card(s, x, 2.1, 3.86, 1.15, { fill: "FFFFFF" });
      iconCircle(s, ic, x + 0.2, 2.4, 0.55, C.accent4);
      text(s, v, x + 0.95, 2.2, 2.8, 0.5, { fontSize: 24, bold: true, color: C.accent4, fontFace: "Cambria" });
      text(s, d, x + 0.95, 2.7, 2.8, 0.5, { fontSize: 11.5, color: C.accent6 });
    });
    const st = (t, c) => ({ text: t, options: { bold: true, color: c } });
    const rows = [
      ["G0", "A real workload has hash imbalance λ ≥ 2 at P = 16", st("Passes", HEX.green), "W2 wiki λ = 7.56 (floor 1.41)"],
      ["G1", "Measured per-key cost CV ≥ 0.3 on a real workload", st("Not measured", HEX.orange), "Only proxies (0.31–0.88); E5 uses synthetic cost"],
      ["G2", "Forecast error ≤ 0.8 × EWMA on W1", st("Fails", HEX.red), "Ratio 1.00 (60 s), 0.86 (15 min): forecast claim withdrawn"],
      ["G3", "Meets SLO with ≤ 0.8 × the fan-out of D-Choices / CheckCo", st("Partly", HEX.orange), "≈ 1 % (0.008×) of D-Choices*/PKG partials; 11× CheckCo* (original PACE)"],
      ["G4", "No baseline beats PACE on attainment and fan-out", st("Holds", HEX.green), "Fresh data: none beats PACE-2 on both"],
    ].map((r) => r.map((c) => (typeof c === "string" ? { text: c } : c)));
    s.addTable([["Gate", "Condition", "Status", "Evidence"].map((h) => ({ text: h, options: { bold: true, color: "FFFFFF", fill: { color: HEX.navy } } })), ...rows], {
      x: 0.67, y: 3.5, w: 12.0, colW: [0.8, 4.6, 1.6, 5.0], fontSize: 12.5, fontFace: "Calibri", color: HEX.text,
      border: { type: "solid", pt: 0.5, color: "D1D5DB" }, margin: [3, 6, 3, 6], rowH: 0.48,
    });
  }

  // ===================================================== 25 OUTCOMES
  pres.addSection({ title: "Outcomes" }); SECTIONS["Outcomes"] = true;
  {
    const s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Outcomes" });
    s.addText("Outcomes and Deliverables", { placeholder: "title" });
    s.addNotes("What the project leaves behind: an algorithm with a clear formulation, an open testbed, a study with honest results, a paper draft and an interactive dashboard. The headline finding: under a latency objective, PACE-2 is the cheapest policy that meets the target at high parallelism and on most Wikimedia cells, while a CheckCo-style planner is cheaper at small scale.");
    const outs = [
      ["route", "PACE and PACE-2", "SLO-driven, cost-weighted key-splitting planner; deterministic Java and Python versions"],
      ["server", "Open Flink testbed", "Two-stage exact aggregation, RouteAssigner, MiniCluster tests; Flink 1.20, Java 17"],
      ["flask", "Trace-driven simulator", "11 partitioners, Lindley queue model, validated against Flink routing"],
      ["database", "Real workloads", "NYC TLC, Wikimedia and Bluesky recordings; aggregates only, IDs salted-hashed"],
      ["book", "Paper draft (IEEE)", "14 pages: formulation, proofs, 8 experiments, ablation, gates, threats to validity"],
      ["display", "Interactive dashboard", "Next.js: live replay of policies, fresh results, ablation, gates"],
    ];
    outs.forEach(([ic, h, d], i) => {
      const x = 0.67 + (i % 3) * 4.07, y = 2.15 + Math.floor(i / 3) * 1.95;
      card(s, x, y, 3.86, 1.75, { fill: "FFFFFF" });
      iconCircle(s, ic, x + 0.22, y + 0.22, 0.52);
      text(s, h, x + 0.9, y + 0.28, 2.85, 0.4, { fontSize: 15, bold: true, color: C.text2 });
      text(s, d, x + 0.22, y + 0.9, 3.45, 0.75, { fontSize: 14 });
    });
    band(s, "Finding: at high parallelism and on most Wikimedia cells, PACE-2 is the cheapest policy that meets the latency target; at small scale CheckCo* is cheaper.", 6.2, 0.7);
  }

  // ===================================================== 26 LIMITATIONS & FUTURE
  {
    const s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Outcomes" });
    s.addText("Limitations and Future Work", { placeholder: "title" });
    s.addNotes("Limitations we state openly: simulated latency, provisional reimplementations, a revision designed after seeing losses (mitigated by fresh-data evaluation), few seeds on some fresh workloads, and no measured real per-key cost. Future work closes the loop in Flink and adds the closest 2026 baselines.");
    card(s, 0.67, 2.15, 5.85, 4.15);
    iconCircle(s, "warn", 0.9, 2.35, 0.5, C.accent3);
    text(s, "Limitations", 1.55, 2.42, 4.5, 0.4, { fontSize: 18, bold: true, color: C.text2 });
    text(s, bullets([
      "Latency is simulated; Flink checks correctness and routing, not timing",
      "CheckCo*, D-/W-Choices* are provisional reimplementations",
      "PACE-2 was designed after earlier losses (evaluated only on fresh data)",
      "Fresh W3 and W4 use one and two seeds",
      "Per-key cost not measured on real data (gate G1)",
    ], { space: 9 }), 0.9, 3.0, 5.4, 3.2, { fontSize: 16 });
    card(s, 6.82, 2.15, 5.85, 4.15, { fill: "FFFFFF" });
    iconCircle(s, "bolt", 7.05, 2.35, 0.5, C.accent4);
    text(s, "Future work", 7.7, 2.42, 4.5, 0.4, { fontSize: 18, bold: true, color: C.text2 });
    text(s, bullets([
      "Closed-loop PACE-2 inside Flink, with latency measured on a cluster",
      "Fix the piece-count rule so PACE matches CheckCo* at small P",
      "Reimplement Sa-Stream and Pd-Stream; more seeds",
      "Measure real per-key cost (enrichment, large state)",
      "Release the testbed and dashboard as a benchmark",
    ], { space: 9 }), 7.05, 3.0, 5.4, 3.2, { fontSize: 16 });
  }

  // ===================================================== 27-28 REFERENCES
  pres.addSection({ title: "References" }); SECTIONS["References"] = true;
  const refs1 = [
    "[1] B. Gedik, “Partitioning functions for stateful data parallelism in stream processing,” VLDB J., 2014.",
    "[2] M. A. U. Nasir et al., “The power of both choices: Practical load balancing for distributed stream processing engines,” ICDE, 2015.",
    "[3] M. A. U. Nasir et al., “When two choices are not enough: Balancing at scale in distributed stream processing,” ICDE, 2016.",
    "[4] N. R. Katsipoulakis, A. Labrinidis, P. K. Chrysanthis, “A holistic view of stream partitioning costs,” PVLDB 10(11), 2017.",
    "[5] M. A. U. Nasir et al., “Load balancing for skewed streams on heterogeneous clusters,” arXiv:1705.09073, 2017.",
    "[6] “PStream: A popularity-aware differentiated distributed stream processing system,” IEEE Trans. Computers, 2021.",
    "[7] Y. Huang et al., “Efficient time-evolving stream processing at scale (FISH),” arXiv:1806.00760, 2018.",
    "[8] M. Hoffmann et al., “Megaphone: Latency-conscious state migration for distributed streaming dataflows,” PVLDB 12(9), 2019.",
    "[9] B. Del Monte et al., “Rhino: Efficient management of very large distributed state for stream processing engines,” SIGMOD, 2020.",
    "[10] Z. Zvara et al., “System-aware dynamic partitioning for batch and streaming workloads,” arXiv:2105.15023, 2021.",
    "[11] R. Gu et al., “Meces: Latency-efficient rescaling via prioritized state migration,” USENIX ATC, 2022.",
    "[12] E. Zapridou, I. Mytilinis, A. Ailamaki, “Dalton: Learned partitioning for distributed data streams,” PVLDB 16(3), 2022.",
    "[13] “An adaptive load balancing strategy for stateful join operator in skewed data stream environments (Aj-Stream),” FGCS, 2023.",
    "[14] S. Chen, D. Zuo, Z. Zhang, “FlexSP: (1+β)-choice based flexible stream partitioning for stateful operators,” ICPP, 2024.",
    "[15] G. Liu et al., “Adaptive key partitioning in distributed stream processing (FlexD),” CCF Trans. HPC 6(2), 2024.",
  ];
  const refs2 = [
    "[16] J. Tan, L. Yang, Y. Guo, “A distributed skewed stream processing system based on scoring high-frequency key perception,” J. Supercomputing 81, 2025.",
    "[17] M. M. Qureshi, H. Chen, “CAG: Aggregation cost aware deterministic distributed stream processing for skewed data,” SSRN preprint, 2025.",
    "[18] V. Q. Ngo, M. Papatriantafilou, “Cuckoo Heavy Keeper and the balancing act of maintaining heavy hitters in stream processing,” PVLDB 18(9), 2025.",
    "[19] “Disaggregated state management in Apache Flink 2.0,” PVLDB 18(12), 2025.",
    "[20] Tan et al., “Adaptive sampling-driven workload balancing for distributed data stream processing (ASWB),” ETRI J., 2026.",
    "[21] “StreamShield: A production-proven resiliency solution for Apache Flink at ByteDance,” arXiv:2602.03189, 2026.",
    "[22] M. A. U. Nasir, R. Sadraei, “CheckCo: Checkpoint-coordinated load balancing for skewed event streams at scale,” arXiv:2611.22476, 2026.",
    "[23] Y. Zhang, Y. Mao, H.-A. Jacobsen, “Fugue: Online elasticity for distributed stateful stream processing,” PVLDB 19(11), 2026.",
    "[24] Sun et al., “Skewness-aware stream partitioning: A key splitting suppression method for distributed stream processing (Sa-Stream),” IEEE Trans. Services Computing 19(4), 2026.",
    "[25] Sun et al., “A popularity-aware discriminative grouping strategy in distributed stream computing systems (Pd-Stream),” IEEE Trans. Mobile Computing 25(6), 2026.",
    "[26] S. Henning et al., “ShuffleBench: A benchmark for large-scale data shuffling operations with distributed stream processing frameworks,” ICPE, 2024.",
    "[27] D. V. Lindley, “The theory of queues with a single server,” Math. Proc. Cambridge Phil. Soc., 1952.",
    "[28] R. L. Graham, “Bounds on multiprocessing timing anomalies,” SIAM J. Appl. Math., 1969.",
    "[29] Apache Flink documentation, “Performance tuning: local-global and split-distinct aggregation.”",
    "[30] Data: NYC TLC Trip Record Data; Wikimedia EventStreams; Bluesky Jetstream.",
  ];
  [[refs1, "References (1/2)"], [refs2, "References (2/2)"]].forEach(([refs, t]) => {
    const s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "References" });
    s.addText(t, { placeholder: "title" });
    text(s, refs.map((r, i) => ({ text: r, options: { breakLine: i < refs.length - 1, paraSpaceAfter: 3 } })), 0.67, 2.1, 12.0, 4.9, { fontSize: 13 });
    s.addNotes("Full bibliographic details for [24] and [25] are in the paper's bibliography; related-work statements marked for verification await full-text reading.");
  });

  await pres.writeFile({ fileName: "PACE_final.pptx" });
  await applyTheme("PACE_final.pptx", THEME);
  console.log("written");
}
main().catch((e) => { console.error(e); process.exit(1); });
