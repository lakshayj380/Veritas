import { useEffect, useMemo, useState } from "react";

interface Ribbon {
  height: number;
  slope: number;
  amplitude: number;
  wavelength: number;
  phase: number;
  duration: number;
  opacity: number;
  ripple?: number;
  reverse?: boolean;
}

// Each window has its own composition and each ribbon moves independently.
const PATTERNS: Record<string, Ribbon[]> = {
  overview: [
    { height: 155, slope: .08, amplitude: 115, wavelength: 310, phase: 0, duration: 18, opacity: .9 },
    { height: 465, slope: -.24, amplitude: 105, wavelength: 270, phase: 1.4, duration: 23, opacity: .55 },
    { height: 745, slope: .18, amplitude: 150, wavelength: 340, phase: 2.2, duration: 27, opacity: .75 },
  ],
  playground: [
    { height: 130, slope: -.08, amplitude: 120, wavelength: 330, phase: 1, duration: 19, opacity: .85 },
    { height: 430, slope: .23, amplitude: 105, wavelength: 280, phase: 2.4, duration: 25, opacity: .48 },
    { height: 775, slope: -.17, amplitude: 145, wavelength: 310, phase: .3, duration: 22, opacity: .8 },
  ],
  documents: [
    { height: 180, slope: .02, amplitude: 120, wavelength: 265, phase: 2, duration: 22, opacity: .85 },
    { height: 500, slope: -.2, amplitude: 140, wavelength: 325, phase: .5, duration: 26, opacity: .52 },
    { height: 730, slope: .12, amplitude: 100, wavelength: 240, phase: 3, duration: 18, opacity: .72 },
  ],
  review: [
    { height: 120, slope: .16, amplitude: 110, wavelength: 260, phase: 1.2, duration: 21, opacity: .8 },
    { height: 420, slope: -.21, amplitude: 150, wavelength: 350, phase: 2.8, duration: 27, opacity: .5 },
    { height: 760, slope: .05, amplitude: 125, wavelength: 300, phase: .6, duration: 19, opacity: .75 },
  ],
  security: [
    { height: 145, slope: -.2, amplitude: 90, wavelength: 350, phase: 2.5, duration: 24, opacity: .8 },
    { height: 475, slope: .19, amplitude: 120, wavelength: 300, phase: .7, duration: 19, opacity: .55 },
    { height: 765, slope: -.1, amplitude: 135, wavelength: 270, phase: 1.8, duration: 28, opacity: .8 },
  ],
  settings: [
    { height: 145, slope: .04, amplitude: 115, wavelength: 190, phase: .3, duration: 17, opacity: .75, ripple: 23 },
    { height: 455, slope: -.08, amplitude: 165, wavelength: 245, phase: 2.2, duration: 22, opacity: .48, ripple: 32, reverse: true },
    { height: 770, slope: .06, amplitude: 140, wavelength: 215, phase: 1.3, duration: 19, opacity: .7, ripple: 28 },
  ],
  team: [
    { height: 135, slope: .15, amplitude: 105, wavelength: 320, phase: 2.7, duration: 23, opacity: .8 },
    { height: 480, slope: -.19, amplitude: 125, wavelength: 280, phase: .8, duration: 18, opacity: .5 },
    { height: 750, slope: .08, amplitude: 150, wavelength: 330, phase: 1.9, duration: 27, opacity: .75 },
  ],
  login: [
    { height: 170, slope: -.12, amplitude: 165, wavelength: 255, phase: 1.7, duration: 13, opacity: .8 },
    { height: 450, slope: .2, amplitude: 150, wavelength: 235, phase: .4, duration: 16, opacity: .48 },
    { height: 750, slope: -.13, amplitude: 185, wavelength: 270, phase: 2.5, duration: 14, opacity: .75 },
  ],
};

/** Cubic curves sampled from a moving sine wave, with matching commands for SVG morphing. */
function wavePath(ribbon: Ribbon, line: number, phase: number, lineCount: number) {
  const gap = 7;
  const ripple = ribbon.ripple ?? 0;
  const rippleFrequency = 1.65 / ribbon.wavelength;
  const ripplePhase = (x: number) => x * rippleFrequency + ribbon.phase * .7 - phase * 2;
  const y = (x: number) => ribbon.height + (line - (lineCount - 1) / 2) * gap + ribbon.slope * (x - 800)
    + ribbon.amplitude * Math.sin(x / ribbon.wavelength + ribbon.phase + phase)
    + ripple * Math.sin(ripplePhase(x));
  const derivative = (x: number) => ribbon.slope + ribbon.amplitude / ribbon.wavelength
    * Math.cos(x / ribbon.wavelength + ribbon.phase + phase) + ripple * rippleFrequency * Math.cos(ripplePhase(x));
  const round = (n: number) => Math.round(n * 10) / 10;
  const step = 220;
  let result = `M -300 ${round(y(-300))}`;
  for (let x = -300; x < 1900; x += step) {
    const end = x + step;
    result += ` C ${round(x + step / 3)} ${round(y(x) + derivative(x) * step / 3)} ${round(end - step / 3)} ${round(y(end) - derivative(end) * step / 3)} ${end} ${round(y(end))}`;
  }
  return result;
}

export function Waves({ page }: { page: string }) {
  const [reducedMotion, setReducedMotion] = useState(() => window.matchMedia("(prefers-reduced-motion: reduce)").matches);
  useEffect(() => {
    const media = window.matchMedia("(prefers-reduced-motion: reduce)");
    const update = () => setReducedMotion(media.matches);
    media.addEventListener("change", update);
    return () => media.removeEventListener("change", update);
  }, []);
  const ribbons = useMemo(() => {
    const phases = [0, Math.PI / 2, Math.PI, Math.PI * 1.5, Math.PI * 2];
    const lineCount = page === "login" ? 17 : page === "settings" ? 14 : 12;
    return (PATTERNS[page] ?? PATTERNS.overview).map((ribbon) => {
      // One multi-line path per ribbon keeps the number of animated elements small.
      const frame = (phase: number) => Array.from({ length: lineCount }, (_, line) => wavePath(ribbon, line, phase, lineCount)).join(" ");
      return { ...ribbon, initial: frame(0), frames: reducedMotion ? "" : phases.map((phase) => frame(ribbon.reverse ? -phase : phase)).join(";") };
    });
  }, [page, reducedMotion]);
  return <div className="app-waves" data-page={page} aria-hidden="true">
    <svg key={page} className="wave-canvas" viewBox="0 0 1600 900" preserveAspectRatio="none">
      {ribbons.map((ribbon, index) => <g key={index} opacity={ribbon.opacity}><path d={ribbon.initial}>
        {!reducedMotion && <animate attributeName="d" values={ribbon.frames}
          dur={`${ribbon.duration}s`} repeatCount="indefinite" calcMode="spline" keyTimes="0;0.25;0.5;0.75;1"
          keySplines="0.42 0 0.58 1;0.42 0 0.58 1;0.42 0 0.58 1;0.42 0 0.58 1" />}
      </path></g>)}
    </svg>
  </div>;
}
