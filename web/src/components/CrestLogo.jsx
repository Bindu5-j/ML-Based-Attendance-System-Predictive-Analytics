// MIT Thandavapura crest/logo mark
export function CrestLogo({ size = 38, className = "" }) {
  return (
    <svg
      className={`crest-logo ${className}`}
      width={size}
      height={size}
      viewBox="0 0 48 48"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      aria-hidden="true"
    >
      <defs>
        <linearGradient id="crestGrad" x1="0" y1="0" x2="48" y2="48" gradientUnits="userSpaceOnUse">
          <stop offset="0%" stopColor="#3b82f6" />
          <stop offset="50%" stopColor="#1d4ed8" />
          <stop offset="100%" stopColor="#1e3a8a" />
        </linearGradient>
        <linearGradient id="goldGrad" x1="0" y1="0" x2="48" y2="48" gradientUnits="userSpaceOnUse">
          <stop offset="0%" stopColor="#fde047" />
          <stop offset="100%" stopColor="#eab308" />
        </linearGradient>
        <filter id="crestShadow" x="-10%" y="-10%" width="130%" height="130%">
          <feDropShadow dx="0" dy="2" stdDeviation="3" floodColor="#0f172a" floodOpacity="0.3" />
        </filter>
      </defs>
      {/* Outer shield container */}
      <path
        d="M24 3L8 9v14c0 10.5 6.8 20.3 16 22 9.2-1.7 16-11.5 16-22V9L24 3Z"
        fill="url(#crestGrad)"
        filter="url(#crestShadow)"
        stroke="rgba(255,255,255,0.2)"
        strokeWidth="1.5"
      />
      {/* Red margin stripe - nod to the ledger identity */}
      <path
        d="M17 10v26c2.2 2 4.5 3.5 7 4.5V8.5L17 10Z"
        fill="#dc2626"
        opacity="0.85"
      />
      {/* Academic Open Book in center */}
      <path
        d="M15 22c3-1 6-0.5 9 1 3-1.5 6-2 9-1v9c-3-1-6-0.5-9 1-3-1.5-6-2-9-1v-9Z"
        fill="#ffffff"
        opacity="0.95"
      />
      <line x1="24" y1="23.5" x2="24" y2="32" stroke="#1e3a8a" strokeWidth="1.2" />
      {/* Tech / ML Sparkle Star at top */}
      <polygon
        points="24,9 25.5,13.5 30,13.5 26.5,16 28,20.5 24,18 20,20.5 21.5,16 18,13.5 22.5,13.5"
        fill="url(#goldGrad)"
      />
    </svg>
  );
}
