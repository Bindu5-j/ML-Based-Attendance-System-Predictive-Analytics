import { useEffect, useState } from "react";

export function AnimatedNumber({ value, duration = 650, decimals = 0, suffix = "" }) {
  const [display, setDisplay] = useState(() => (typeof value === "number" ? 0 : value));

  useEffect(() => {
    if (typeof value !== "number" || isNaN(value)) {
      setDisplay(value);
      return;
    }

    // Check for reduced motion preference
    const prefersReducedMotion =
      typeof window !== "undefined" &&
      window.matchMedia &&
      window.matchMedia("(prefers-reduced-motion: reduce)").matches;

    if (prefersReducedMotion) {
      setDisplay(value);
      return;
    }

    let start = 0;
    const end = value;
    const startTime = performance.now();

    function step(now) {
      const elapsed = now - startTime;
      const progress = Math.min(elapsed / duration, 1);
      // easeOutExpo
      const ease = progress === 1 ? 1 : 1 - Math.pow(2, -10 * progress);
      const current = start + (end - start) * ease;
      setDisplay(current);

      if (progress < 1) {
        requestAnimationFrame(step);
      } else {
        setDisplay(end);
      }
    }

    const handle = requestAnimationFrame(step);
    return () => cancelAnimationFrame(handle);
  }, [value, duration]);

  if (value === null || value === undefined) return <span>–</span>;
  if (typeof display !== "number" || isNaN(display)) return <span>{display}{suffix}</span>;

  return (
    <span className="num">
      {display.toFixed(decimals)}
      {suffix}
    </span>
  );
}
