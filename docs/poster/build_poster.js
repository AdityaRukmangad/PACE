// PACE A1 poster in the course poster template's layout (two white panels on an indigo
// gradient, gradient section bars, six-step methodology flow, result cards).
// Build: NODE_PATH=<dir with pptxgenjs> node build_poster.js  ->  PACE_poster.pptx
const path = require("path");
const pptxgen = require("pptxgenjs");

const A = (f) => path.join(__dirname, "assets", f);
const W = 23.39, H = 33.11;           // A1 portrait, inches
const k = W / 924;                    // layout is drawn on a 924-unit-wide grid
const u = (v) => +(v * k).toFixed(3);

const SERIF = "Cambria", SANS = "Calibri";
const INK = "1A1A2E", MUTED = "5B6275";

const pres = new pptxgen();
pres.defineLayout({ name: "A1P", width: W, height: H });
pres.layout = "A1P";
pres.title = "PACE poster";
const s = pres.addSlide();
s.background = { path: A("bg.png") };

const text = (t, x, y, w, h, o = {}) =>
  s.addText(t, { x: u(x), y: u(y), w: u(w), h: u(h), margin: 0, isTextBox: true,
    fontFace: SERIF, color: INK, fontSize: 24, valign: "top", ...o });
const rrect = (x, y, w, h, fill, line, r = 0.25) =>
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: u(x), y: u(y), w: u(w), h: u(h),
    fill: { color: fill }, line: line ? { color: line, width: 1.5 } : { type: "none" }, rectRadius: r });
const bar = (title, x, y, w, h = 25) => {
  s.addImage({ path: A("bar.png"), x: u(x), y: u(y), w: u(w), h: u(h) });
  text(title, x, y, w, h, { fontSize: 32, bold: true, color: "FFFFFF", align: "center", valign: "middle" });
};

// ── Header ──────────────────────────────────────────────────────────────────
s.addImage({ path: A("logo_white.png"), x: u(12), y: u(10), w: u(90), h: u(90) });
text("Go, change the world", 700, 6, 212, 18, { fontSize: 26, italic: true, color: "FFFFFF", align: "right" });
text("RV College of Engineering, Bengaluru - 560059", 150, 10, 625, 26,
  { fontFace: SANS, fontSize: 48, bold: true, color: "FFFFFF", align: "center" });
text("TITLE: PACE: PREDICTIVE, COST-AWARE, SLO-DRIVEN KEY SPLITTING FOR SKEWED STREAM AGGREGATION",
  100, 42, 724, 22, { fontFace: SANS, fontSize: 25, bold: true, color: "FFFFFF", align: "center", valign: "middle" });
text([
  { text: "Aditya Rukmangad  1RV23CD004", options: { breakLine: true } },
  { text: "Anuj Devpura  1RV23CD010", options: { breakLine: true } },
  { text: "Dhruv Dhankher  1RV23CD015" },
], 112, 72, 220, 36, { fontSize: 21, color: "FFFFFF", lineSpacingMultiple: 0.95 });
text("AI372IA · Stream Processing Analytics", 300, 80, 360, 22,
  { fontFace: SANS, fontSize: 32, bold: true, color: "FFFFFF", align: "center", valign: "middle" });
text([
  { text: "Dr. Jyoti Shetty,", options: { breakLine: true } },
  { text: "Associate Professor,", options: { breakLine: true } },
  { text: "Dept of Computer Science & Engineering" },
], 640, 72, 276, 36, { fontSize: 21, color: "FFFFFF", align: "right", lineSpacingMultiple: 0.95 });

// ── Panels ──────────────────────────────────────────────────────────────────
rrect(8, 111, 458, 1192, "FFFFFF", null, 0.35);
rrect(470, 111, 446, 1192, "FFFFFF", null, 0.35);

// ── Left column ─────────────────────────────────────────────────────────────
const LX = 17, LW = 440;
const body = { fontSize: 30, align: "justify", lineSpacingMultiple: 1.0 };

bar("Introduction", LX, 117, LW);
text("Stream processors such as Apache Flink send all records of a key to one worker. Real streams are skewed: a few hot keys (a viral post, a busy taxi zone) overload a few workers, and the slowest worker sets throughput and 99th-percentile (p99) latency. Splitting a hot key restores balance, but each split adds a partial result to merge and a copy of state. PACE asks: how few splits keep a stated latency target?",
  LX + 2, 146, LW - 4, 146, body);

bar("Problem Definition", LX, 300, LW);
text([
  { text: "Existing partitioners leave three gaps:", options: { breakLine: true } },
  { text: "They minimise imbalance, not latency: balancing beyond the p99 target only adds splits.", options: { bullet: true, breakLine: true } },
  { text: "They count tuples, so costly keys are misjudged.", options: { bullet: true, breakLine: true } },
  { text: "They react to past skew, so latency spikes when hot keys change.", options: { bullet: true, breakLine: true } },
  { text: "Changing routing usually means migrating keyed state.", options: { bullet: true } },
], LX + 2, 329, LW - 4, 150, { ...body, paraSpaceAfter: 2 });

bar("Objectives", LX, 484, LW);
text([
  { text: "Use the fewest splits that keep every worker under a cap derived from a p99 target.", options: { bullet: { type: "number" }, breakLine: true } },
  { text: "Forecast hot-key load, weight it by per-record cost, add an uncertainty margin.", options: { bullet: { type: "number" }, breakLine: true } },
  { text: "Correct the cap online from observed p99.", options: { bullet: { type: "number" }, breakLine: true } },
  { text: "Re-plan at window boundaries: exact results, no state moves.", options: { bullet: { type: "number" }, breakLine: true } },
  { text: "Compare fairly against nine partitioners on real and synthetic streams.", options: { bullet: { type: "number" }, breakLine: true } },
  { text: "Check the ranking on a real Apache Flink job.", options: { bullet: { type: "number" } } },
], LX + 2, 513, LW - 4, 222, { ...body, align: "left", paraSpaceAfter: 2 });

bar("Methodology", LX, 730, LW);
const steps = [
  ["01", "RECORD & REPLAY STREAMS", "1F5FAF", "EEF4FC",
    ["Record NYC taxi trips, Wikimedia edits and Bluesky likes once; replay locally.",
     "Synthetic Zipf stream with drift, labelled synthetic."]],
  ["02", "FORECAST COST-WEIGHTED LOAD", "2E8A65", "EEF8F2",
    ["EWMA blended with a seasonal model, times per-key cost.",
     "Upper forecast with a 0.9-quantile error margin."]],
  ["03", "LATENCY TARGET TO CAP", "23868C", "EEF8F8",
    ["M/G/1 tail approximation gives the largest safe utilisation.",
     "Integral controller corrects it from observed p99."]],
  ["04", "PLAN MINIMUM SPLITS", "D08A35", "FFF6EA",
    ["Size pieces, place them by list scheduling, repair overloads.",
     "Two-stage aggregation keeps results exact; no state moves."]],
  ["05", "SIMULATE & SCORE", "8A5BBF", "F6F2FB",
    ["Exact FIFO queue per worker (Lindley) gives p99 per window.",
     "Win = fewest extra partials among policies meeting the 90% target."]],
  ["06", "VALIDATE IN FLINK", "1F4E9A", "EEF3FB",
    ["Flink 1.20 two-stage job: exactness and routing fidelity.",
     "Measure throughput and p99 on a MiniCluster."]],
];
const CW = 200, CH = 166, cx = [LX + 4, LX + 236], cy = [762, 944, 1126];
const pos = [[0, 0], [1, 0], [1, 1], [0, 1], [0, 2], [1, 2]];
steps.forEach(([n, title, col, fill, pts], i) => {
  const x = cx[pos[i][0]], y = cy[pos[i][1]];
  rrect(x, y, CW, CH, fill, col, 0.5);
  s.addShape(pres.shapes.OVAL, { x: u(x + 9), y: u(y + 9), w: u(26), h: u(26), fill: { color: col }, line: { type: "none" } });
  text(n, x + 9, y + 9, 26, 26, { fontFace: SANS, fontSize: 20, bold: true, color: "FFFFFF", align: "center", valign: "middle" });
  text(title, x + 40, y + 12, CW - 46, 20, { fontFace: SANS, fontSize: 20, bold: true, color: col, valign: "middle" });
  s.addShape(pres.shapes.LINE, { x: u(x + 12), y: u(y + 39), w: u(CW - 24), h: 0, line: { color: "D5DBE6", width: 1 } });
  text(pts.map((p, j) => ({ text: p, options: { bullet: true, breakLine: j < pts.length - 1 } })),
    x + 12, y + 45, CW - 22, CH - 50, { fontSize: 25, paraSpaceAfter: 6, lineSpacingMultiple: 0.98 });
});
const arrow = (shape, x, y, w, h, col) =>
  s.addShape(shape, { x: u(x), y: u(y), w: u(w), h: u(h), fill: { color: col }, line: { type: "none" } });
arrow(pres.shapes.RIGHT_ARROW, cx[0] + CW + 7, cy[0] + CH / 2 - 8, 18, 16, "235497");
arrow(pres.shapes.DOWN_ARROW, cx[1] + CW / 2 - 8, cy[0] + CH + 3, 16, 11, "2E8A65");
arrow(pres.shapes.LEFT_ARROW, cx[0] + CW + 7, cy[1] + CH / 2 - 8, 18, 16, "23868C");
arrow(pres.shapes.DOWN_ARROW, cx[0] + CW / 2 - 8, cy[1] + CH + 3, 16, 11, "D08A35");
arrow(pres.shapes.RIGHT_ARROW, cx[0] + CW + 7, cy[2] + CH / 2 - 8, 18, 16, "8A5BBF");

// ── Right column ────────────────────────────────────────────────────────────
const RX = 478, RW = 430;
bar("Tools used", RX, 117, RW);
const th = { fontFace: SANS, bold: true, fontSize: 20, color: "2B2B2B", fill: { color: "E2E8F4" } };
const tc = (t, b) => ({ text: t, options: { fontFace: SERIF, fontSize: 20, bold: !!b, color: INK } });
const rows = [
  ["Stream runtime", "Apache Flink 1.20.6 (MiniCluster), Java 17, Maven"],
  ["Data sources", "Bluesky Jetstream, Wikimedia streams, NYC taxi trips"],
  ["Simulation", "Python 3.11, NumPy, pandas; Lindley FIFO queue model"],
  ["Aggregates", "DataSketches HyperLogLog, t-digest, HdrHistogram"],
  ["Statistics", "SciPy tests (Wilcoxon, Holm); HiGHS exact optimum"],
  ["Storage & checks", "Parquet, DuckDB result diff; pytest, JUnit, jqwik"],
  ["Dashboard", "Next.js, React, TypeScript, D3"],
];
s.addTable([
  [{ text: "CATEGORY", options: th }, { text: "TOOLS / METHODS", options: th }],
  ...rows.map(([a, b]) => [tc(a, true), tc(b)]),
], { x: u(RX + 6), y: u(146), w: u(RW - 12), colW: [u(108), u(RW - 120)], rowH: u(14),
  border: { type: "solid", pt: 0.75, color: "D9DFEA" }, margin: [0.04, 0.1, 0.04, 0.1], valign: "middle" });

bar("Results and Discussions", RX, 280, RW);
const card = (y, h, col, fill, tag, big, desc, note) => {
  rrect(RX + 4, y, RW - 8, h, fill, col, 0.12);
  s.addShape(pres.shapes.RECTANGLE, { x: u(RX + 4), y: u(y + 1), w: u(4), h: u(h - 2), fill: { color: col }, line: { type: "none" } });
  text(tag, RX + 16, y + 5, RW - 30, 12, { fontFace: SANS, fontSize: 19, bold: true, color: col });
  text(big, RX + 16, y + 19, RW - 30, 18, { fontFace: SANS, fontSize: 36, bold: true, color: "16163A" });
  text(desc, RX + 16, y + 44, RW - 30, h - 74, { fontSize: 24, lineSpacingMultiple: 0.98 });
  text(note, RX + 16, y + h - 30, RW - 30, 27, { fontSize: 21, italic: true, color: MUTED, lineSpacingMultiple: 0.95 });
};
card(309, 116, "2875B4", "F0F5FC", "HELD-OUT DATA  |  35 TEST CELLS, 10 POLICIES",
  "16 / 35 wins  ·  SLO met in 34 / 35",
  "PACE-2 wins the most cells of any policy; the runner-up CheckCo* wins 13 but meets the 90% target in only 15.",
  "Not a majority: CheckCo* is cheaper at small parallelism; round-robin attains 0.98 vs 0.95 at 79× the partials.");
card(431, 106, "2E8A65", "F0F8F4", "DRIFT RECOVERY  |  HOT-SET CHANGE (SYNTHETIC, SIMULATED)",
  "2 windows  vs  5–19",
  "Windows above the latency target after the hot keys change. In-window escalation reacts before the next plan.",
  "Forecast-only designs (PACE, CheckCo*) wait for the next plan.");
card(543, 106, "7B52B5", "F7F3FB", "MEASURED IN FLINK  |  MINICLUSTER, P = 4",
  "105k  vs  77k records/s",
  "Maximum throughput of PACE-2 vs hash routing on a skewed trace; p99 at 90k rec/s: 816 ms vs 3,801 ms.",
  "One 4-core machine with replayed plans: the ranking holds; absolute numbers will differ on a cluster.");
rrect(RX + 4, 655, RW - 8, 116, "EFF3FC", "9DB0DE", 0.12);
rrect(RX + 14, 662, 110, 14, "1F55A8", null, 0.5);
text("WHERE PACE LOSES", RX + 14, 662, 110, 14, { fontFace: SANS, fontSize: 17, bold: true, color: "FFFFFF", align: "center", valign: "middle" });
text("Against exact optima of 1,620 small instances, the planner uses about 4× the minimum splits, all from its conservative piece-size rule; its placement is optimal for that rule.",
  RX + 14, 681, RW - 28, 58, { fontSize: 24, bold: true, color: "16163A", lineSpacingMultiple: 0.98 });
text("On taxi data PACE-lazy wins more cells; at small parallelism and low skew CheckCo* wins with fewer partials.",
  RX + 14, 739, RW - 28, 30, { fontSize: 23, lineSpacingMultiple: 0.98 });

bar("Conclusions", RX, 779, RW);
text([
  { text: "A latency-derived cap with cost-weighted forecasts gives the most wins on held-out data and meets the SLO in 34 of 35 cells.", options: { bullet: true, breakLine: true } },
  { text: "In-window escalation is the clearest gain: recovery after drift in 2 windows instead of 5–19.", options: { bullet: true, breakLine: true } },
  { text: "Re-planning only at window boundaries keeps results exact in Flink with no state migration.", options: { bullet: true, breakLine: true } },
  { text: "No policy wins everywhere: simpler partitioners stay the better choice at small parallelism and low skew.", options: { bullet: true } },
], RX + 4, 809, RW - 8, 160, { ...body, fontSize: 26, paraSpaceAfter: 3 });

bar("References", RX, 970, RW);
text([
  { text: "[1] M. A. U. Nasir et al., “The power of both choices: Practical load balancing for distributed stream processing engines,” Proc. IEEE ICDE, pp. 137–148, 2015.", options: { breakLine: true } },
  { text: "[2] M. A. U. Nasir et al., “When two choices are not enough: Balancing at scale in distributed stream processing,” Proc. IEEE ICDE, pp. 589–600, 2016.", options: { breakLine: true } },
  { text: "[3] N. R. Katsipoulakis, A. Labrinidis and P. K. Chrysanthis, “A holistic view of stream partitioning costs,” Proc. VLDB Endowment, 10(11), pp. 1286–1297, 2017.", options: { breakLine: true } },
  { text: "[4] P. Carbone et al., “State management in Apache Flink: Consistent stateful distributed stream processing,” Proc. VLDB Endowment, 10(12), pp. 1718–1729, 2017.", options: { breakLine: true } },
  { text: "[5] M. Fragkoulis, P. Carbone, V. Kalavri and A. Katsifodimos, “A survey on the evolution of stream processing systems,” The VLDB Journal, 33(2), pp. 507–541, 2024.", options: { breakLine: true } },
  { text: "[6] R. L. Graham, “Bounds on multiprocessing timing anomalies,” SIAM J. Applied Mathematics, 17(2), pp. 416–429, 1969." },
], RX + 4, 999, RW - 8, 296, { fontSize: 24, align: "justify", paraSpaceAfter: 4 });

pres.writeFile({ fileName: path.join(__dirname, "PACE_poster.pptx") }).then((f) => console.log("wrote", f));
