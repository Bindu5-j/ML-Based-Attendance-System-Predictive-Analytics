// Plain-SVG charts for the analytics pages (no chart library).
// Rules followed: thin bars (max 24px) with 4px rounded ends and a square baseline, 2px gaps between
// touching bars, hairline grid, a legend whenever there are two or more series, hover/focus tooltips that
// never hold the only copy of a value (every chart has a table view), text never coloured like the data.
import { useEffect, useRef, useState } from "react";

// Colours are CSS variables (styles.css) so light and dark mode each use steps validated for their own
// surface: series ink blue / orange / aqua, present blue / absent red.
export const SERIES = { blue: "var(--s1)", orange: "var(--s2)", aqua: "var(--s3)" };
export const STATUS = { present: "var(--s-present)", absent: "var(--s-absent)" };
export const RISK_COLOR = { critical: "var(--r-critical)", high: "var(--r-high)", medium: "var(--r-medium)",
                            low: "var(--r-low)", unknown: "var(--r-unknown)" };

function useWidth(fallback = 560) {
  const ref = useRef(null);
  const [w, setW] = useState(fallback);
  useEffect(() => {
    const el = ref.current;
    if (!el || typeof ResizeObserver === "undefined") return undefined;
    const ro = new ResizeObserver(([e]) => setW(Math.max(260, Math.floor(e.contentRect.width))));
    ro.observe(el);
    return () => ro.disconnect();
  }, []);
  return [ref, w];
}

function colPath(x, y, w, h, rounded = true) {
  if (h <= 0) return "";
  const r = rounded ? Math.min(4, h, w / 2) : 0;
  return `M${x},${y + h}L${x},${y + r}Q${x},${y} ${x + r},${y}L${x + w - r},${y}Q${x + w},${y} ${x + w},${y + r}L${x + w},${y + h}Z`;
}

function barPath(x, y, w, h) {  // horizontal bar: square at the baseline (left), rounded at the tip
  if (w <= 0) return "";
  const r = Math.min(4, w, h / 2);
  return `M${x},${y}L${x + w - r},${y}Q${x + w},${y} ${x + w},${y + r}L${x + w},${y + h - r}Q${x + w},${y + h} ${x + w - r},${y + h}L${x},${y + h}Z`;
}

function niceMax(v) {
  if (v <= 5) return 5;
  const p = 10 ** Math.floor(Math.log10(v));
  const m = [1, 2, 2.5, 5, 10].find((s) => s * p >= v);
  return m * p;
}

const fmtNum = (v) => (v === null || v === undefined ? "–" : Number.isInteger(v) ? v.toLocaleString("en-IN") : v.toFixed(1));

// ---------------------------------------------------------------- frame: title, legend, table toggle
export function ChartCard({ title, subtitle, legend, table, children, footer }) {
  const [asTable, setAsTable] = useState(false);
  return (
    <figure className="chart-card">
      <figcaption>
        <div>
          <h3>{title}</h3>
          {subtitle && <p className="muted">{subtitle}</p>}
        </div>
        {table && (
          <button type="button" className="btn ghost small" aria-pressed={asTable} onClick={() => setAsTable(!asTable)}>
            {asTable ? "Show chart" : "Show table"}
          </button>
        )}
      </figcaption>
      {legend && legend.length > 1 && !asTable && (
        <ul className="legend">
          {legend.map((l) => <li key={l.label}><span className="swatch" style={{ background: l.color }} />{l.label}</li>)}
        </ul>
      )}
      {asTable && table ? (
        <div className="table-wrap">
          <table>
            <thead><tr>{table.columns.map((c) => <th key={c}>{c}</th>)}</tr></thead>
            <tbody>{table.rows.map((r, i) => <tr key={i}>{r.map((c, j) => <td key={j} className={j ? "num" : ""}>{c}</td>)}</tr>)}</tbody>
          </table>
        </div>
      ) : children}
      {footer && <p className="muted chart-foot">{footer}</p>}
    </figure>
  );
}

function Tooltip({ tip, width }) {
  if (!tip) return null;
  const left = Math.min(Math.max(tip.x - 90, 0), width - 190);
  return (
    <div className="chart-tip" style={{ left, top: Math.max(tip.y - 12, 0) }} role="status">
      <strong>{tip.title}</strong>
      {tip.lines.map((l) => (
        <div key={l.label} className="tip-line">
          {l.color && <span className="tip-key" style={{ background: l.color }} />}
          <b>{l.value}</b> <span>{l.label}</span>
        </div>
      ))}
    </div>
  );
}

// ---------------------------------------------------------------- vertical columns (single, grouped or stacked)
export function Columns({ categories, series, stacked = false, percent = true, threshold, height = 230,
                          label = "Chart", tipExtra }) {
  const [ref, width] = useWidth();
  const [tip, setTip] = useState(null);
  const pad = { l: 40, r: 12, t: 14, b: 30 };
  const plotW = width - pad.l - pad.r;
  const plotH = height - pad.t - pad.b;
  const n = Math.max(categories.length, 1);
  const band = plotW / n;
  const totals = categories.map((c) => series.reduce((s, se) => s + (c.values[se.key] || 0), 0));
  const rawMax = percent ? 100 : Math.max(1, ...(stacked ? totals : categories.flatMap((c) => series.map((s) => c.values[s.key] || 0))));
  const max = percent ? 100 : niceMax(rawMax);
  const y = (v) => pad.t + plotH - (v / max) * plotH;
  const ticks = [0, 0.25, 0.5, 0.75, 1].map((f) => Math.round(f * max * 10) / 10);
  const k = stacked ? 1 : series.length;
  const barW = Math.max(4, Math.min(24, (band * 0.72 - (k - 1) * 2) / k));
  const groupW = k * barW + (k - 1) * 2;
  const labelEvery = Math.ceil(n / Math.max(1, Math.floor(plotW / 56)));
  const valueLabels = !stacked && series.length === 1 && n <= 8;
  const unit = percent ? "%" : "";

  function show(i, e) {
    const c = categories[i];
    const box = ref.current.getBoundingClientRect();
    const px = e && e.clientX ? e.clientX - box.left : pad.l + band * (i + 0.5);
    setTip({
      x: px, y: e && e.clientY ? e.clientY - box.top - 70 : pad.t,
      title: c.label,
      lines: [...series.map((s) => ({ label: s.label, color: series.length > 1 ? s.color : null,
                                      value: c.values[s.key] === null || c.values[s.key] === undefined ? "–" : fmtNum(c.values[s.key]) + unit })),
              ...(tipExtra ? tipExtra(c) : [])],
    });
  }

  return (
    <div ref={ref} className="chart-box">
      <svg className="chart" width={width} height={height} viewBox={`0 0 ${width} ${height}`} role="img" aria-label={label}>
        {ticks.map((v) => (
          <g key={v}>
            <line x1={pad.l} x2={width - pad.r} y1={y(v)} y2={y(v)} className="grid" />
            <text x={pad.l - 6} y={y(v) + 4} className="axis" textAnchor="end">{fmtNum(v)}{unit}</text>
          </g>
        ))}
        {categories.map((c, i) => {
          const x0 = pad.l + band * i + (band - groupW) / 2;
          let acc = 0;
          const visible = series.filter((s) => (c.values[s.key] || 0) > 0);
          return (
            <g key={c.key}>
              {series.map((s, j) => {
                const v = c.values[s.key];
                if (v === null || v === undefined) return null;
                if (stacked) {
                  const top = visible[visible.length - 1] === s;
                  const y1 = y(acc + v);
                  const h = y(acc) - y1 - (acc > 0 ? 2 : 0);
                  acc += v;
                  return <path key={s.key} d={colPath(x0, y1, barW, Math.max(h, 0), top)} style={{ fill: s.color }} />;
                }
                const x = x0 + j * (barW + 2);
                return <path key={s.key} d={colPath(x, y(v), barW, y(0) - y(v))} style={{ fill: c.colors?.[s.key] || s.color }} />;
              })}
              {valueLabels && c.values[series[0].key] !== null && c.values[series[0].key] !== undefined && (
                <text x={x0 + barW / 2} y={y(c.values[series[0].key]) - 5} className="value" textAnchor="middle">
                  {fmtNum(c.values[series[0].key])}{unit}
                </text>
              )}
              {i % labelEvery === 0 && (
                <text x={pad.l + band * (i + 0.5)} y={height - 10} className="axis" textAnchor="middle">{c.short || c.label}</text>
              )}
              <rect x={pad.l + band * i} y={pad.t} width={band} height={plotH} className="hit" tabIndex={0}
                    aria-label={`${c.label}: ${series.map((s) => `${s.label} ${fmtNum(c.values[s.key])}${unit}`).join(", ")}`}
                    onPointerEnter={(e) => show(i, e)} onPointerMove={(e) => show(i, e)} onPointerLeave={() => setTip(null)}
                    onFocus={() => show(i)} onBlur={() => setTip(null)} />
            </g>
          );
        })}
        {threshold !== undefined && percent && (
          <g pointerEvents="none">
            <line x1={pad.l} x2={width - pad.r} y1={y(threshold)} y2={y(threshold)} className="threshold-line" />
          </g>
        )}
        <line x1={pad.l} x2={width - pad.r} y1={y(0)} y2={y(0)} className="baseline" />
      </svg>
      <Tooltip tip={tip} width={width} />
    </div>
  );
}

// ---------------------------------------------------------------- horizontal bars (one series, labelled rows)
export function Bars({ rows, max, unit = "", label = "Chart", threshold }) {
  const [ref, width] = useWidth();
  const rowH = 30;
  const longest = Math.max(...rows.map((r) => String(r.label).length), 4);
  const labelW = Math.min(Math.max(70, longest * 8.4 + 18), width * 0.45);
  const valueW = 56;
  const plotW = width - labelW - valueW;
  const top = Math.max(max ?? 0, ...rows.map((r) => r.value || 0), 1);
  const scale = (v) => (v / top) * plotW;
  const height = rows.length * rowH + 6;
  return (
    <div ref={ref} className="chart-box">
      <svg className="chart" width={width} height={height} viewBox={`0 0 ${width} ${height}`} role="img" aria-label={label}>
        {rows.map((r, i) => {
          const yy = i * rowH + 6;
          return (
            <g key={r.key || r.label}>
              <text x={labelW - 8} y={yy + 15} className="label" textAnchor="end">{r.label}</text>
              <rect x={labelW} y={yy + 4} width={plotW} height={14} className="track" />
              {r.value > 0 && <path d={barPath(labelW, yy + 4, scale(r.value), 14)} style={{ fill: r.color }} />}
              <text x={labelW + (r.value > 0 ? scale(r.value) : 0) + 6} y={yy + 15} className="value">
                {r.value === null || r.value === undefined ? "–" : fmtNum(r.value) + unit}
              </text>
              <title>{`${r.label}: ${fmtNum(r.value)}${unit}${r.title ? " – " + r.title : ""}`}</title>
            </g>
          );
        })}
        {threshold !== undefined && (
          <line x1={labelW + scale(threshold)} x2={labelW + scale(threshold)} y1={0} y2={height} className="threshold-line" />
        )}
      </svg>
    </div>
  );
}

// ---------------------------------------------------------------- scatter: predicted vs actual (0-100 on both axes)
export function Scatter({ points, xKey, yKey, color = SERIES.blue, threshold, label = "Chart",
                          xLabel = "Actual", yLabel = "Predicted" }) {
  const [ref, width] = useWidth();
  const [tip, setTip] = useState(null);
  const size = Math.min(width, 420);
  const pad = { l: 44, r: 12, t: 12, b: 40 };
  const plot = size - pad.l - pad.r;
  const height = plot + pad.t + pad.b;
  const sx = (v) => pad.l + (v / 100) * plot;
  const sy = (v) => pad.t + plot - (v / 100) * plot;
  const ticks = [0, 25, 50, 75, 100];

  function move(e) {
    const box = e.currentTarget.getBoundingClientRect();
    const mx = ((e.clientX - box.left) / box.width) * size;
    const my = ((e.clientY - box.top) / box.height) * height;
    let best = null;
    let bd = 28 * 28;  // nearest point within 28px
    for (const p of points) {
      const d = (sx(p[xKey]) - mx) ** 2 + (sy(p[yKey]) - my) ** 2;
      if (d < bd) { bd = d; best = p; }
    }
    if (!best) { setTip(null); return; }
    const err = best[yKey] - best[xKey];
    setTip({ x: sx(best[xKey]), y: sy(best[yKey]) - 70, title: "One test snapshot", point: best,
             lines: [{ label: xLabel, value: best[xKey] + "%" }, { label: yLabel, value: best[yKey] + "%" },
                     { label: "error", value: (err > 0 ? "+" : "") + err.toFixed(1) + " pts" }] });
  }

  return (
    <div ref={ref} className="chart-box">
      <svg className="chart" width={size} height={height} viewBox={`0 0 ${size} ${height}`} role="img" aria-label={label}
           onPointerMove={move} onPointerLeave={() => setTip(null)}>
        {ticks.map((v) => (
          <g key={v}>
            <line x1={pad.l} x2={pad.l + plot} y1={sy(v)} y2={sy(v)} className="grid" />
            <line x1={sx(v)} x2={sx(v)} y1={pad.t} y2={pad.t + plot} className="grid" />
            <text x={pad.l - 6} y={sy(v) + 4} className="axis" textAnchor="end">{v}</text>
            <text x={sx(v)} y={pad.t + plot + 16} className="axis" textAnchor="middle">{v}</text>
          </g>
        ))}
        <line x1={sx(0)} y1={sy(0)} x2={sx(100)} y2={sy(100)} className="diagonal" />
        {threshold !== undefined && (
          <>
            <line x1={sx(threshold)} x2={sx(threshold)} y1={pad.t} y2={pad.t + plot} className="threshold-line" />
            <line x1={pad.l} x2={pad.l + plot} y1={sy(threshold)} y2={sy(threshold)} className="threshold-line" />
          </>
        )}
        {points.map((p, i) => (
          <circle key={i} cx={sx(p[xKey])} cy={sy(p[yKey])} r={4} style={{ fill: color }} fillOpacity={0.55}
                  className="dot-ring" strokeWidth={1.5} />
        ))}
        {tip && <circle cx={sx(tip.point[xKey])} cy={sy(tip.point[yKey])} r={6} style={{ fill: color }} className="dot-ring" strokeWidth={2} />}
        <text x={pad.l + plot / 2} y={height - 4} className="axis" textAnchor="middle">{xLabel} final %</text>
        <text x={12} y={pad.t + plot / 2} className="axis" textAnchor="middle" transform={`rotate(-90 12 ${pad.t + plot / 2})`}>{yLabel} %</text>
      </svg>
      <Tooltip tip={tip} width={size} />
    </div>
  );
}
