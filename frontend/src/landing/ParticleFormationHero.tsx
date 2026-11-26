import { useEffect, useRef } from 'react';
import { createPortal } from 'react-dom';
import { getParticleLayout, smoothParticleLayout, type ParticleLayout } from './particleLayout';

type Grain = {
  x: number; y: number; vx: number; vy: number;
  tx: number; ty: number; r: number; alpha: number;
  seed: number; delay: number; strength: number; halo: boolean; extraDust: boolean; shade: number;
};

export default function ParticleFormationHero() {
  const markerRef = useRef<HTMLDivElement>(null);
  const canvasRef = useRef<HTMLCanvasElement>(null);

  useEffect(() => {
    const marker = markerRef.current!;
    const canvas = canvasRef.current!;
    const finalSlot = document.querySelector<HTMLElement>('.final-shield-space');
    const ctx = canvas.getContext('2d')!;
    const reduced = matchMedia('(prefers-reduced-motion: reduce)');
    let width = 0, height = 0, raf = 0, elapsed = 0, last = 0;
    let grains: Grain[] = [];
    let heroVisible = false, running = false;
    let layout: ParticleLayout = { x: 0, y: 0, scale: 1, progress: 0, endProgress: 0 };
    let targetLayout = layout;
    let hasLayout = false;
    const pointer = { clientX: 0, clientY: 0, previousClientX: 0, previousClientY: 0, active: false };
    const lightColors = ['14,23,36', '93,128,170', '63,119,189'];
    const darkColors = ['243,247,252', '138,168,206', '121,188,255'];

    function applyLayout() {
      canvas.style.transform = `translate3d(${layout.x}px, ${layout.y}px, 0) scale(${layout.scale})`;
      canvas.style.opacity = '1';
    }

    function updateLayout(immediate = false) {
      const rect = marker.getBoundingClientRect();
      const endRect = finalSlot?.getBoundingClientRect();
      targetLayout = getParticleLayout({
        left: rect.left, top: rect.top, width: rect.width, height: rect.height,
        scrollY: window.scrollY, viewportWidth: window.innerWidth,
        viewportHeight: window.innerHeight, reducedMotion: reduced.matches,
        finalSlot: endRect ? { left: endRect.left, top: endRect.top, width: endRect.width, height: endRect.height } : undefined,
      });
      if (immediate || !hasLayout || reduced.matches) {
        layout = targetLayout;
        hasLayout = true;
        applyLayout();
      }
    }

    function resize() {
      const rect = marker.getBoundingClientRect();
      width = rect.width;
      height = rect.height;
      if (!width || !height) return;
      const dpr = Math.min(devicePixelRatio || 1, 1.5);
      canvas.width = Math.round(width * dpr);
      canvas.height = Math.round(height * dpr);
      canvas.style.width = `${width}px`;
      canvas.style.height = `${height}px`;
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);

      const offscreen = document.createElement('canvas');
      offscreen.width = 280;
      offscreen.height = 300;
      const shape = offscreen.getContext('2d')!;
      shape.strokeStyle = 'white';
      shape.lineWidth = 12;
      shape.lineCap = 'round';
      shape.lineJoin = 'round';
      shape.beginPath();
      shape.moveTo(140, 17);
      shape.lineTo(241, 54);
      shape.lineTo(241, 135);
      shape.bezierCurveTo(241, 210, 193, 258, 140, 280);
      shape.bezierCurveTo(87, 258, 39, 210, 39, 135);
      shape.lineTo(39, 54);
      shape.closePath();
      shape.stroke();
      shape.lineWidth = 14;
      shape.beginPath();
      shape.moveTo(91, 145);
      shape.lineTo(125, 179);
      shape.lineTo(192, 108);
      shape.stroke();
      const pixels = shape.getImageData(0, 0, 280, 300).data;
      const points: [number, number][] = [];
      for (let y = 0; y < 300; y++) {
        for (let x = 0; x < 280; x++) {
          if (pixels[(y * 280 + x) * 4 + 3] > 100) points.push([x, y]);
        }
      }

      const scale = Math.min(width * .58 / 280, height * .86 / 300, 1.4);
      const baseCount = width < 600 ? 2200 : 8500;
      const extraDustCount = width < 600 ? 1400 : 3800;
      grains = Array.from({ length: baseCount + extraDustCount }, (_, index) => {
        const extraDust = index >= baseCount;
        const halo = extraDust || Math.random() < .2;
        const point = points[Math.floor(Math.random() * points.length)];
        let tx = (point[0] - 140) * scale + width / 2;
        let ty = (point[1] - 150) * scale + height * .52;
        if (halo) {
          // Keep the extra dust behind the shield instead of spreading it thinly across the entire hero.
          const dustWidth = extraDust ? Math.min(width * .72, 500 * scale) : width * .78;
          tx = width / 2 + (Math.random() - .5) * dustWidth;
          ty = height * .52 + (Math.random() - .5) * height * .8;
        }
        const angle = Math.random() * Math.PI * 2;
        const radius = Math.random() ** .6 * width * .48;
        return {
          x: elapsed > 0 || reduced.matches ? tx : width / 2 + Math.cos(angle) * radius,
          y: elapsed > 0 || reduced.matches ? ty : height * .52 + Math.sin(angle) * radius * .48,
          vx: 0, vy: 0, tx, ty, r: extraDust ? .28 + Math.random() * .25 : (Math.random() < .8 ? .35 : .7),
          alpha: extraDust ? .2 + Math.random() * .34 : .15 + Math.random() * .48, seed: Math.random() * 10,
          delay: .1 + Math.random() * .55, strength: 7 + Math.random() * 4,
          halo, extraDust, shade: Math.floor(Math.random() * 3),
        };
      });
      updateLayout(true);
    }

    function draw(now: number) {
      if (document.hidden || (!heroVisible && (reduced.matches || (targetLayout.progress === 0 && targetLayout.endProgress === 0)))) {
        running = false;
        return;
      }
      const dt = Math.min((now - last) / 1000 || 0, .04);
      last = now;
      if (!reduced.matches) {
        elapsed += dt;
        layout = smoothParticleLayout(layout, targetLayout, dt);
        applyLayout();
      }
      ctx.clearRect(0, 0, width, height);
      const colors = document.documentElement.dataset.theme === 'dark' ? darkColors : lightColors;
      const pointerX = (pointer.clientX - layout.x) / layout.scale;
      const pointerY = (pointer.clientY - layout.y) / layout.scale;
      const previousX = (pointer.previousClientX - layout.x) / layout.scale;
      const previousY = (pointer.previousClientY - layout.y) / layout.scale;
      const pathX = pointerX - previousX;
      const pathY = pointerY - previousY;
      const pathLength = pathX * pathX + pathY * pathY;
      // Keep the pointer's influence comfortable in screen pixels as the canvas gets smaller.
      const interactionRadius = Math.min(350, 100 / layout.scale);
      const radiusSquared = interactionRadius * interactionRadius;
      const repulsion = Math.min(3000, 750 / layout.scale);
      const damping = Math.pow(.06, dt);
      const breathing = Math.sin(elapsed * .85) * .006;
      // Extra atmospheric dust appears around the full-size shield, then fades as it shrinks.
      const fullSize = Math.max(1 - layout.progress, layout.endProgress);
      const dustVisibility = reduced.matches ? 1 : Math.min(1, Math.max(0, (elapsed - .35) / 1.5)) * fullSize;

      for (const p of grains) {
        if (p.extraDust && dustVisibility < .01) continue;
        if (!reduced.matches) {
          const pull = Math.min(1, Math.max(0, (elapsed - p.delay) / .6)) * (p.halo ? .12 : 1);
          const drift = p.halo ? 26 * (1 + layout.progress * .4) : 1.8;
          const driftX = Math.sin(elapsed * .7 + p.seed);
          const driftY = Math.cos(elapsed * .6 + p.seed);
          const haloContraction = p.halo ? 1 - fullSize * (p.extraDust ? .28 : .55) : 1;
          const targetX = width / 2 + (p.tx - width / 2) * haloContraction;
          const targetY = height * .52 + (p.ty - height * .52) * haloContraction;
          const dx = targetX + (targetX - width / 2) * breathing + driftX * drift - p.x;
          const dy = targetY + (targetY - height * .52) * breathing + driftY * drift - p.y;
          p.vx += (dx * p.strength * pull + driftX * 2.2) * dt;
          p.vy += (dy * p.strength * pull + driftY * 2) * dt;
          if (pointer.active) {
            const along = pathLength ? Math.max(0, Math.min(1, ((p.x - previousX) * pathX + (p.y - previousY) * pathY) / pathLength)) : 0;
            const mx = p.x - (previousX + along * pathX);
            const my = p.y - (previousY + along * pathY);
            const distanceSquared = mx * mx + my * my;
            if (distanceSquared < radiusSquared && distanceSquared > 1) {
              const distance = Math.sqrt(distanceSquared);
              const force = (1 - distance / interactionRadius) * repulsion;
              p.vx += mx / distance * force * dt;
              p.vy += my / distance * force * dt;
            }
          }
          p.vx *= damping;
          p.vy *= damping;
          p.x += p.vx * dt;
          p.y += p.vy * dt;
        }
        const shimmer = reduced.matches ? 1 : .88 + .12 * Math.sin(elapsed * .8 + p.seed);
        const foregroundAlpha = Math.min(.95, p.alpha * 1.75 + (p.halo ? 0 : .14));
        const particleAlpha = foregroundAlpha * shimmer * (p.extraDust ? dustVisibility : 1);
        ctx.fillStyle = `rgba(${colors[p.shade]},${particleAlpha})`;
        ctx.fillRect(p.x, p.y, p.r * 2, p.r * 2);
      }
      pointer.previousClientX = pointer.clientX;
      pointer.previousClientY = pointer.clientY;
      if (!reduced.matches) raf = requestAnimationFrame(draw);
      else running = false;
    }

    function syncPlayback(redraw = false) {
      const shouldRun = !document.hidden && (heroVisible || (!reduced.matches && (targetLayout.progress > 0 || targetLayout.endProgress > 0)));
      if (!shouldRun) {
        cancelAnimationFrame(raf);
        running = false;
      } else if (!running || redraw) {
        cancelAnimationFrame(raf);
        last = 0;
        running = true;
        raf = requestAnimationFrame(draw);
      }
    }
    function onPointer(event: PointerEvent) {
      if (event.pointerType !== 'mouse') return;
      pointer.clientX = event.clientX;
      pointer.clientY = event.clientY;
      if (!pointer.active) {
        pointer.previousClientX = event.clientX;
        pointer.previousClientY = event.clientY;
      }
      pointer.active = true;
    }
    function onPointerLeave() { pointer.active = false; }
    function onScroll() { updateLayout(); syncPlayback(); }
    function onResize() { resize(); syncPlayback(true); }
    function onMotionChange() {
      if (reduced.matches) for (const p of grains) { p.x = p.tx; p.y = p.ty; p.vx = 0; p.vy = 0; }
      updateLayout(true);
      syncPlayback(true);
    }
    function onVisibilityChange() { syncPlayback(true); }
    const themeObserver = new MutationObserver(() => { if (reduced.matches) syncPlayback(true); });
    themeObserver.observe(document.documentElement, { attributes: true, attributeFilter: ['data-theme'] });
    const observer = new IntersectionObserver(([entry]) => { heroVisible = entry.isIntersecting; syncPlayback(true); });
    resize();
    observer.observe(marker);
    window.addEventListener('resize', onResize);
    window.addEventListener('scroll', onScroll, { passive: true });
    window.addEventListener('pointermove', onPointer, { passive: true });
    document.addEventListener('pointerleave', onPointerLeave);
    document.addEventListener('visibilitychange', onVisibilityChange);
    reduced.addEventListener('change', onMotionChange);

    return () => {
      cancelAnimationFrame(raf);
      observer.disconnect();
      themeObserver.disconnect();
      window.removeEventListener('resize', onResize);
      window.removeEventListener('scroll', onScroll);
      window.removeEventListener('pointermove', onPointer);
      document.removeEventListener('pointerleave', onPointerLeave);
      document.removeEventListener('visibilitychange', onVisibilityChange);
      reduced.removeEventListener('change', onMotionChange);
    };
  }, []);

  return <>
    <div ref={markerRef} className="particle-canvas" aria-hidden="true" />
    {createPortal(<canvas ref={canvasRef} className="particle-follower" aria-hidden="true" />, document.body)}
  </>;
}
