import { AnimatedNumber } from "./AnimatedNumber";

export function DonutGauge({
  percent = 0,
  threshold = 75,
  size = 140,
  strokeWidth = 12,
  label = "Overall Attendance",
  sublabel = "",
}) {
  const r = (size - strokeWidth) / 2;
  const c = 2 * Math.PI * r;
  const safePercent = Math.min(100, Math.max(0, percent || 0));
  const strokeDashoffset = c - (safePercent / 100) * c;
  const isBelow = safePercent < threshold;
  const strokeColor = isBelow ? "var(--margin-red)" : "var(--present)";

  // Threshold marker angle in degrees: starts at -90deg (top)
  const thresholdAngle = -90 + (threshold / 100) * 360;
  const rad = (thresholdAngle * Math.PI) / 180;
  const tx = size / 2 + r * Math.cos(rad);
  const ty = size / 2 + r * Math.sin(rad);

  return (
    <div className="donut-gauge-card" role="region" aria-label={`${label}: ${safePercent}%`}>
      <div className="donut-svg-wrap" style={{ width: size, height: size }}>
        <svg width={size} height={size} viewBox={`0 0 ${size} ${size}`}>
          {/* Background Track */}
          <circle
            cx={size / 2}
            cy={size / 2}
            r={r}
            fill="none"
            stroke="var(--rule)"
            strokeWidth={strokeWidth}
          />
          {/* Animated Value Arc */}
          <circle
            className="donut-arc"
            cx={size / 2}
            cy={size / 2}
            r={r}
            fill="none"
            stroke={strokeColor}
            strokeWidth={strokeWidth}
            strokeDasharray={c}
            strokeDashoffset={strokeDashoffset}
            strokeLinecap="round"
            transform={`rotate(-90 ${size / 2} ${size / 2})`}
            style={{
              transition: "stroke-dashoffset 0.8s cubic-bezier(0.16, 1, 0.3, 1)",
            }}
          />
          {/* Threshold Marker tick */}
          {threshold > 0 && threshold < 100 && (
            <circle
              cx={tx}
              cy={ty}
              r={strokeWidth / 3}
              fill="#ffffff"
              stroke="var(--ink)"
              strokeWidth="2"
              title={`Threshold: ${threshold}%`}
            />
          )}
        </svg>
        <div className="donut-center-text">
          <div className={`donut-value ${isBelow ? "below" : ""}`}>
            <AnimatedNumber value={safePercent} decimals={1} suffix="%" />
          </div>
          <div className="donut-target-note">Target: {threshold}%</div>
        </div>
      </div>
      <div className="donut-meta">
        <strong className="donut-label">{label}</strong>
        {sublabel && <span className="donut-sublabel">{sublabel}</span>}
      </div>
    </div>
  );
}
