type Scale = ((v: number) => number) & { ticks?: (n?: number) => number[] };

/** Horizontal axis with optional vertical gridlines up to y = top. */
export function XAxis({ scale, values, y, top, fmt, label, labelX }: {
  scale: Scale; values: number[]; y: number; top?: number; fmt: (v: number) => string;
  label?: string; labelX?: number;
}) {
  return (
    <g className="axis">
      {values.map((v) => (
        <g key={v} transform={`translate(${scale(v)},0)`}>
          {top !== undefined && <line className="grid" y1={top} y2={y} />}
          <line y1={y} y2={y + 4} />
          <text y={y + 16} textAnchor="middle">{fmt(v)}</text>
        </g>
      ))}
      {label && <text className="axis-label" x={labelX} y={y + 32} textAnchor="middle">{label}</text>}
    </g>
  );
}

/** Vertical axis with optional horizontal gridlines across to x = right. */
export function YAxis({ scale, values, x, right, fmt, label, labelY }: {
  scale: Scale; values: number[]; x: number; right?: number; fmt: (v: number) => string;
  label?: string; labelY?: number;
}) {
  return (
    <g className="axis">
      {values.map((v) => (
        <g key={v} transform={`translate(0,${scale(v)})`}>
          {right !== undefined && <line className="grid" x1={x} x2={right} />}
          <text x={x - 6} dy="0.35em" textAnchor="end">{fmt(v)}</text>
        </g>
      ))}
      {label && (
        <text className="axis-label" transform={`translate(12,${labelY}) rotate(-90)`} textAnchor="middle">{label}</text>
      )}
    </g>
  );
}
