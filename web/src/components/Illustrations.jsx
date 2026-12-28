// Custom inline vector SVG illustrations (100% self-contained, theme-aware)

export function LoginHeroIllustration({ className = "" }) {
  return (
    <svg
      className={`illustration-login ${className}`}
      viewBox="0 0 520 420"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      aria-hidden="true"
    >
      <defs>
        <linearGradient id="skyGrad" x1="0" y1="0" x2="520" y2="420" gradientUnits="userSpaceOnUse">
          <stop offset="0%" stopColor="#1e3a8a" stopOpacity="0.8" />
          <stop offset="100%" stopColor="#0f172a" stopOpacity="0.95" />
        </linearGradient>
        <linearGradient id="scanGrad" x1="0" y1="0" x2="0" y2="100%" gradientUnits="userSpaceOnUse">
          <stop offset="0%" stopColor="#38bdf8" stopOpacity="0" />
          <stop offset="50%" stopColor="#38bdf8" stopOpacity="0.6" />
          <stop offset="100%" stopColor="#38bdf8" stopOpacity="0" />
        </linearGradient>
        <linearGradient id="cardGrad" x1="0" y1="0" x2="200" y2="140" gradientUnits="userSpaceOnUse">
          <stop offset="0%" stopColor="#ffffff" stopOpacity="0.14" />
          <stop offset="100%" stopColor="#ffffff" stopOpacity="0.04" />
        </linearGradient>
      </defs>

      {/* Ambient background glow & grid lines */}
      <circle cx="260" cy="200" r="160" fill="#2563eb" fillOpacity="0.15" filter="blur(50px)" />
      <g stroke="rgba(255,255,255,0.06)" strokeWidth="1">
        <line x1="40" y1="80" x2="480" y2="80" />
        <line x1="40" y1="160" x2="480" y2="160" />
        <line x1="40" y1="240" x2="480" y2="240" />
        <line x1="40" y1="320" x2="480" y2="320" />
        <line x1="120" y1="40" x2="120" y2="380" />
        <line x1="260" y1="40" x2="260" y2="380" />
        <line x1="400" y1="40" x2="400" y2="380" />
      </g>

      {/* Red Ledger Margin Rule */}
      <line x1="90" y1="30" x2="90" y2="390" stroke="#ef4444" strokeWidth="2.5" strokeOpacity="0.75" />

      {/* Campus Institution Gateway / Columns in background */}
      <path
        d="M60 360h400v8H60zM140 250h20v110h-20zM210 250h20v110h-20zM290 250h20v110h-20zM360 250h20v110h-20zM120 250h280l-140-50z"
        fill="rgba(255,255,255,0.08)"
      />

      {/* Central Smart Face-Recognition Box */}
      <g transform="translate(160, 70)">
        {/* Glass Card Backdrop */}
        <rect width="200" height="230" rx="16" fill="url(#cardGrad)" stroke="rgba(255,255,255,0.2)" strokeWidth="1.5" />

        {/* Reticle Target Brackets */}
        <path d="M30 46v-16h16" stroke="#38bdf8" strokeWidth="3" strokeLinecap="round" />
        <path d="M170 46v-16h-16" stroke="#38bdf8" strokeWidth="3" strokeLinecap="round" />
        <path d="M30 154v16h16" stroke="#38bdf8" strokeWidth="3" strokeLinecap="round" />
        <path d="M170 154v16h-16" stroke="#38bdf8" strokeWidth="3" strokeLinecap="round" />

        {/* Student Avatar Silhouette */}
        <circle cx="100" cy="85" r="32" fill="#93c5fd" fillOpacity="0.4" stroke="#93c5fd" strokeWidth="1.5" />
        <path d="M60 160c0-22 18-38 40-38s40 16 40 38" fill="#93c5fd" fillOpacity="0.4" />

        {/* Biometric Mesh Landmarks */}
        <circle cx="90" cy="80" r="2.5" fill="#38bdf8" />
        <circle cx="110" cy="80" r="2.5" fill="#38bdf8" />
        <circle cx="100" cy="92" r="2" fill="#38bdf8" />
        <path d="M92 102c4 3 12 3 16 0" stroke="#38bdf8" strokeWidth="1.5" strokeLinecap="round" />
        <line x1="90" y1="80" x2="100" y2="92" stroke="#38bdf8" strokeWidth="0.8" strokeDasharray="2 2" />
        <line x1="110" y1="80" x2="100" y2="92" stroke="#38bdf8" strokeWidth="0.8" strokeDasharray="2 2" />

        {/* Animated Scanning Beam effect */}
        <rect x="25" y="35" width="150" height="135" fill="url(#scanGrad)" className="scan-beam-anim" />

        {/* Confidence Badge */}
        <g transform="translate(45, 185)">
          <rect width="110" height="26" rx="13" fill="#10b981" fillOpacity="0.25" stroke="#10b981" strokeWidth="1" />
          <circle cx="18" cy="13" r="4" fill="#10b981" />
          <text x="32" y="17" fill="#6ee7b7" fontSize="11" fontWeight="700" fontFamily="sans-serif">MATCH 98.4%</text>
        </g>
      </g>

      {/* Floating Attendance Verified Ledger Badges */}
      <g transform="translate(60, 140)">
        <rect width="90" height="52" rx="10" fill="#0f172a" fillOpacity="0.85" stroke="rgba(255,255,255,0.15)" strokeWidth="1" />
        <circle cx="22" cy="26" r="10" fill="#10b981" />
        <path d="m18 26 3 3 6-6" stroke="#ffffff" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />
        <text x="40" y="23" fill="#ffffff" fontSize="11" fontWeight="700" fontFamily="sans-serif">Marked</text>
        <text x="40" y="37" fill="#94a3b8" fontSize="9" fontFamily="sans-serif">CS-A · 09:02</text>
      </g>

      <g transform="translate(370, 210)">
        <rect width="96" height="52" rx="10" fill="#0f172a" fillOpacity="0.85" stroke="rgba(255,255,255,0.15)" strokeWidth="1" />
        <circle cx="22" cy="26" r="10" fill="#3b82f6" />
        <text x="17" y="30" fill="#ffffff" fontSize="12" fontWeight="bold">92%</text>
        <text x="42" y="23" fill="#ffffff" fontSize="11" fontWeight="700" fontFamily="sans-serif">On Track</text>
        <text x="42" y="37" fill="#94a3b8" fontSize="9" fontFamily="sans-serif">Semester VII</text>
      </g>
    </svg>
  );
}

export function EmptyStateIllustration({ type = "general", className = "" }) {
  return (
    <svg
      className={`illustration-empty ${className}`}
      width="140"
      height="110"
      viewBox="0 0 140 110"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      aria-hidden="true"
    >
      <circle cx="70" cy="55" r="45" fill="var(--paper)" stroke="var(--rule)" strokeWidth="1.5" />
      {type === "students" && (
        <g stroke="var(--ink-soft)" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
          <circle cx="70" cy="45" r="14" fill="var(--surface)" />
          <path d="M48 76c0-12 10-20 22-20s22 8 22 20" />
          <circle cx="92" cy="40" r="8" fill="var(--surface)" />
          <path d="M88 64c5-5 13-5 18 0" />
        </g>
      )}
      {type === "sessions" && (
        <g stroke="var(--ink-soft)" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
          <rect x="45" y="32" width="50" height="46" rx="6" fill="var(--surface)" />
          <line x1="58" y1="26" x2="58" y2="34" />
          <line x1="82" y1="26" x2="82" y2="34" />
          <line x1="45" y1="44" x2="95" y2="44" />
          <circle cx="70" cy="58" r="6" stroke="var(--action)" fill="var(--surface)" />
        </g>
      )}
      {type === "alerts" && (
        <g stroke="var(--ink-soft)" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
          <path d="M50 72h40M60 72a10 10 0 0 0 20 0M70 30c-12 0-20 8-20 20v14l-6 8h52l-6-8V50c0-12-8-20-20-20z" fill="var(--surface)" />
          <circle cx="85" cy="35" r="4" fill="var(--present)" stroke="none" />
        </g>
      )}
      {type === "predictions" && (
        <g stroke="var(--ink-soft)" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
          <path d="m46 72 16-16 12 12 20-22" stroke="var(--action)" />
          <path d="M84 46h10v10" stroke="var(--action)" />
          <circle cx="70" cy="55" r="3" fill="var(--action)" />
        </g>
      )}
      {type === "general" && (
        <g stroke="var(--ink-soft)" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
          <rect x="48" y="30" width="44" height="52" rx="4" fill="var(--surface)" />
          <line x1="56" y1="42" x2="84" y2="42" />
          <line x1="56" y1="52" x2="78" y2="52" />
          <line x1="56" y1="62" x2="72" y2="62" stroke="var(--margin-red)" />
        </g>
      )}
    </svg>
  );
}

export function FaceGuideIllustration({ className = "" }) {
  return (
    <svg
      className={`illustration-faceguide ${className}`}
      width="160"
      height="160"
      viewBox="0 0 160 160"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      aria-hidden="true"
    >
      <rect width="160" height="160" rx="16" fill="rgba(15,22,38,0.04)" stroke="var(--rule)" strokeWidth="1.5" />
      {/* Corner scan target brackets */}
      <path d="M25 45V30h15" stroke="var(--action)" strokeWidth="3" strokeLinecap="round" />
      <path d="M135 45V30h-15" stroke="var(--action)" strokeWidth="3" strokeLinecap="round" />
      <path d="M25 115v15h15" stroke="var(--action)" strokeWidth="3" strokeLinecap="round" />
      <path d="M135 115v15h-15" stroke="var(--action)" strokeWidth="3" strokeLinecap="round" />

      {/* Head silhouette */}
      <circle cx="80" cy="72" r="30" fill="var(--surface)" stroke="var(--ink-soft)" strokeWidth="2" />
      <path d="M48 136c0-20 14-32 32-32s32 12 32 32" fill="var(--surface)" stroke="var(--ink-soft)" strokeWidth="2" />

      {/* Facial landmarks */}
      <circle cx="70" cy="68" r="2.5" fill="var(--action)" />
      <circle cx="90" cy="68" r="2.5" fill="var(--action)" />
      <circle cx="80" cy="80" r="2" fill="var(--action)" />
      <path d="M73 90c3 2 11 2 14 0" stroke="var(--action)" strokeWidth="1.5" strokeLinecap="round" />
    </svg>
  );
}

export function NotFoundIllustration({ className = "" }) {
  return (
    <svg
      className={`illustration-notfound ${className}`}
      width="180"
      height="140"
      viewBox="0 0 180 140"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      aria-hidden="true"
    >
      <circle cx="90" cy="70" r="55" fill="var(--paper)" stroke="var(--rule)" strokeWidth="1.5" />
      <rect x="55" y="32" width="70" height="80" rx="6" fill="var(--surface)" stroke="var(--rule-strong)" strokeWidth="1.5" />
      {/* Red margin stripe */}
      <line x1="68" y1="32" x2="68" y2="112" stroke="var(--margin-red)" strokeWidth="2" />
      <text x="80" y="66" fill="var(--ink)" fontSize="20" fontWeight="bold" fontFamily="sans-serif">404</text>
      <text x="80" y="86" fill="var(--muted)" fontSize="10" fontFamily="sans-serif">MISSING</text>
    </svg>
  );
}

export function PasswordShieldIllustration({ className = "" }) {
  return (
    <svg
      className={`illustration-shield ${className}`}
      width="140"
      height="140"
      viewBox="0 0 140 140"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      aria-hidden="true"
    >
      <circle cx="70" cy="70" r="55" fill="var(--paper)" />
      <path
        d="M70 24L38 38v34c0 24 14 44 32 48 18-4 32-24 32-48V38L70 24Z"
        fill="var(--surface)"
        stroke="var(--action)"
        strokeWidth="2.5"
      />
      <circle cx="70" cy="62" r="10" fill="var(--action)" fillOpacity="0.1" stroke="var(--action)" strokeWidth="2" />
      <path d="M70 72v16M66 88h8" stroke="var(--action)" strokeWidth="2.5" strokeLinecap="round" />
    </svg>
  );
}

export function BannerPattern() {
  return (
    <svg
      className="banner-pattern"
      viewBox="0 0 300 120"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      aria-hidden="true"
    >
      <circle cx="260" cy="20" r="90" fill="currentColor" fillOpacity="0.04" />
      <circle cx="210" cy="90" r="60" fill="currentColor" fillOpacity="0.03" />
      <g stroke="currentColor" strokeOpacity="0.08" strokeWidth="1.2">
        <line x1="160" y1="20" x2="280" y2="20" />
        <line x1="180" y1="44" x2="290" y2="44" />
        <line x1="200" y1="68" x2="270" y2="68" />
        <line x1="150" y1="92" x2="260" y2="92" />
      </g>
    </svg>
  );
}
