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
// Methodology as a system diagram: per-window pipeline, slow (p99 feedback) and fast
// (in-window escalation) loops, then the evaluation chain.
const ln = (x, y, w, h, col, o = {}) =>
  s.addShape(pres.shapes.LINE, { x: u(x), y: u(y), w: u(w), h: u(h),
    line: { color: col, width: 3, ...o.line }, flipH: !!o.flipH, flipV: !!o.flipV });
const node = (x, y, w, h, n, title, body, col, fill, bodySize = 18) => {
  rrect(x, y, w, h, fill, col, 0.18);
  s.addShape(pres.shapes.OVAL, { x: u(x + 6), y: u(y + 6), w: u(20), h: u(20), fill: { color: col }, line: { type: "none" } });
  text(n, x + 6, y + 6, 20, 20, { fontFace: SANS, fontSize: 16, bold: true, color: "FFFFFF", align: "center", valign: "middle" });
  text(title, x + 30, y + 5, w - 34, 22, { fontFace: SANS, fontSize: 17, bold: true, color: col, valign: "middle", lineSpacingMultiple: 0.9 });
  s.addShape(pres.shapes.LINE, { x: u(x + 8), y: u(y + 31), w: u(w - 16), h: 0, line: { color: "D5DBE6", width: 1 } });
  text(body, x + 8, y + 35, w - 16, h - 39, { fontSize: bodySize, lineSpacingMultiple: 0.95 });
};
const AR = { endArrowType: "triangle" };

text("PER WINDOW, FOR EACH OPERATOR", LX + 4, 764, 300, 12, { fontFace: SANS, fontSize: 15, bold: true, color: MUTED });

// Row 1: pipeline
const bw = 96, by = 780, bh = 128, bx = [21, 133, 245, 357];
node(bx[0], by, bw, bh, "1", "STREAMS", "NYC taxi, Wikimedia edits, Bluesky likes; Zipf with drift (synthetic).", "1F5FAF", "EEF4FC", 20);
node(bx[1], by, bw, bh, "2", "FORECAST", "EWMA + seasonal, × per-key cost, + 0.9-quantile error margin.", "2E8A65", "EEF8F2", 20);
node(bx[2], by, bw, bh, "4", "PLAN SPLITS", "Fewest pieces so every worker stays under C; list scheduling + repair.", "D08A35", "FFF6EA", 20);
node(bx[3], by, bw, bh, "5", "FLINK ROUTER", "Two-stage aggregation keeps results exact; no state moves.", "1F4E9A", "EEF3FB", 20);
[0, 1, 2].forEach((i) => ln(bx[i] + bw + 1, by + bh / 2, 14, 0, "6B7385", { line: AR }));

// Row 2: latency target -> cap, with feedback from the router
const cx0 = 133, cw = 208, cy0 = 946, ch = 92;
node(cx0, cy0, cw, ch, "3", "LATENCY TARGET → CAP C",
  "M/G/1 tail model gives the largest safe load; an integral controller corrects it online.", "23868C", "EEF8F8", 21);
text([{ text: "p99", options: { breakLine: true } }, { text: "target T" }], 21, cy0 + 26, 70, 34,
  { fontFace: SANS, fontSize: 20, bold: true, color: "23868C", align: "center", valign: "middle" });
ln(92, cy0 + 43, 40, 0, "23868C", { line: AR });
ln(bx[2] + bw / 2, by + bh + 1, 0, cy0 - by - bh - 2, "23868C", { flipV: true, line: AR });
text("cap C", bx[2] + bw / 2 + 4, by + bh + 10, 50, 14, { fontFace: SANS, fontSize: 16, bold: true, color: "23868C" });
// slow loop: observed p99 back to the controller
const fx = bx[3] + 30, fy = cy0 + ch - 18;
ln(fx, by + bh + 1, 0, fy - by - bh - 1, "1F4E9A");
ln(cx0 + cw + 1, fy, fx - cx0 - cw - 1, 0, "1F4E9A", { flipH: true, line: AR });
text("observed p99", cx0 + cw + 4, fy + 3, 90, 14, { fontFace: SANS, fontSize: 15, bold: true, color: "1F4E9A" });
// fast loop: dashed, from the router to its legend
const qx = bx[3] + 80;
ln(qx, by + bh + 1, 0, 1062 - by - bh - 1, "8A5BBF", { line: { dashType: "dash", width: 3 } });

// Row 3: loop legend
rrect(21, 1062, 210, 58, "F4F6FA", "B8C2D6", 0.2);
ln(30, 1076, 28, 0, "1F4E9A");
text("Slow loop · every window", 62, 1068, 165, 16, { fontFace: SANS, fontSize: 17, bold: true, color: "1F4E9A" });
text("Re-plan at the window boundary from observed p99.", 30, 1086, 196, 30, { fontSize: 19, lineSpacingMultiple: 0.95 });
rrect(243, 1062, 210, 58, "F7F3FB", "C9B6E4", 0.2);
ln(252, 1076, 28, 0, "8A5BBF", { line: { dashType: "dash", width: 3 } });
text("Fast loop · inside window", 284, 1068, 165, 16, { fontFace: SANS, fontSize: 17, bold: true, color: "8A5BBF" });
text("PACE-2 gives unforecast hot keys more workers at once.", 252, 1086, 196, 30, { fontSize: 19, lineSpacingMultiple: 0.95 });

// Row 4: evaluation chain
s.addShape(pres.shapes.LINE, { x: u(21), y: u(1141), w: u(432), h: 0, line: { color: "C9D1E0", width: 1.5, dashType: "dash" } });
rrect(178, 1134, 118, 15, "5B4FB0", null, 0.5);
text("HOW WE EVALUATE", 178, 1134, 118, 15, { fontFace: SANS, fontSize: 15, bold: true, color: "FFFFFF", align: "center", valign: "middle" });
const ew = 132, ey = 1160, eh = 120, ex = [21, 171, 321];
node(ex[0], ey, ew, eh, "A", "SIMULATE", "Exact FIFO queue per worker gives p99 each window; routing matches Flink within 0.8%.", "8A5BBF", "F6F2FB", 20);
node(ex[1], ey, ew, eh, "B", "COMPARE", "10 policies on held-out data, rules fixed in advance; win = fewest partials at ≥\u00A090%\u00A0SLO.", "6B4FB0", "F3F1FB", 20);
node(ex[2], ey, ew, eh, "C", "VALIDATE IN FLINK", "MiniCluster, P = 4: exact results, throughput and p99 against hash and round-robin.", "4A55A8", "F0F2FB", 20);
[0, 1].forEach((i) => ln(ex[i] + ew + 1, ey + eh / 2, 16, 0, "6B7385", { line: AR }));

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
