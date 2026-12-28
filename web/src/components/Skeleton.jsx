export function Skeleton({ width, height = 18, borderRadius = 6, className = "", style = {} }) {
  return (
    <span
      className={`skeleton-shimmer ${className}`}
      style={{
        width: width !== undefined ? width : "100%",
        height,
        borderRadius,
        display: "inline-block",
        ...style,
      }}
      aria-hidden="true"
    />
  );
}

export function SkeletonTable({ rows = 5, cols = 4 }) {
  return (
    <div className="skeleton-table" aria-label="Loading content..." role="status">
      <div className="skeleton-table-header">
        {Array.from({ length: cols }).map((_, i) => (
          <Skeleton key={i} height={20} width={`${85 / cols}%`} borderRadius={4} />
        ))}
      </div>
      <div className="skeleton-table-body">
        {Array.from({ length: rows }).map((_, r) => (
          <div key={r} className="skeleton-table-row">
            {Array.from({ length: cols }).map((_, c) => (
              <Skeleton
                key={c}
                height={16}
                width={c === 0 ? "70%" : c === cols - 1 ? "40%" : "60%"}
                borderRadius={4}
              />
            ))}
          </div>
        ))}
      </div>
    </div>
  );
}

export function SkeletonCard() {
  return (
    <div className="skeleton-card" aria-label="Loading..." role="status">
      <Skeleton height={24} width="45%" borderRadius={4} />
      <Skeleton height={14} width="80%" borderRadius={4} style={{ marginTop: 8 }} />
      <div style={{ marginTop: 16 }}>
        <Skeleton height={42} width="100%" borderRadius={8} />
      </div>
    </div>
  );
}
