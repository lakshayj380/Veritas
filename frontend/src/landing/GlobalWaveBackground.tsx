import { useEffect, useRef } from 'react';

type Dust = { x: number; y: number; tx: number; ty: number; vx: number; vy: number; size: number; alpha: number; phase: number; shade: number };

/** One continuous, viewport-sized field avoids hard seams between page sections. */
export default function GlobalWaveBackground() {
  const ref = useRef<HTMLCanvasElement>(null);

  useEffect(() => {
    const canvas = ref.current!;
    const ctx = canvas.getContext('2d')!;
    const reduced = matchMedia('(prefers-reduced-motion: reduce)');
    let width = 0, height = 0, sampleCount = 0;
    let raf = 0, running = false, last = 0, time = 0;
    let targetScroll = window.scrollY, smoothScroll = window.scrollY;
    let dust: Dust[] = [];
    const pointer = { x: 0, y: 0, previousX: 0, previousY: 0, active: false };
    let sinFirst = new Float32Array(0), cosFirst = new Float32Array(0);
    let sinSecond = new Float32Array(0), cosSecond = new Float32Array(0);
    let envelope = new Float32Array(0), landscape = new Float32Array(0);
    const step = 14;

    function resize() {
      width = window.innerWidth;
      height = window.innerHeight;
      const dpr = Math.min(window.devicePixelRatio || 1, 1.5);
      canvas.width = Math.round(width * dpr);
      canvas.height = Math.round(height * dpr);
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      const dustCount = Math.min(4200, Math.max(750, Math.round(width * height / 340)));
      dust = Array.from({ length: dustCount }, () => {
        const x = Math.random() * width, y = Math.random() * height;
        return {
        x, y, tx: x, ty: y, vx: 0, vy: 0,
        size: .35 + Math.random() * .5,
        alpha: .18 + Math.random() * .27,
        phase: Math.random() * Math.PI * 2,
        shade: Math.floor(Math.random() * 3),
      }; });
      sampleCount = Math.ceil(width / step) + 1;
      sinFirst = new Float32Array(sampleCount);
      cosFirst = new Float32Array(sampleCount);
      sinSecond = new Float32Array(sampleCount);
      cosSecond = new Float32Array(sampleCount);
      envelope = new Float32Array(sampleCount);
      landscape = new Float32Array(sampleCount);
      for (let j = 0; j < sampleCount; j++) {
        const u = Math.min(j * step / width, 1);
        sinFirst[j] = Math.sin(u * 8.5);
        cosFirst[j] = Math.cos(u * 8.5);
        sinSecond[j] = Math.sin(u * 15.5);
        cosSecond[j] = Math.cos(u * 15.5);
        envelope[j] = Math.max(0, Math.sin(Math.PI * u)) ** .7;
        const rise = Math.exp(-(((u - .52) / .23) ** 2));
        const valley = Math.exp(-(((u - .83) / .14) ** 2));
        landscape[j] = (-rise * .14 + valley * .075) * height;
      }
    }

    function draw(now: number) {
      if (document.hidden) { running = false; return; }
      const dt = last ? Math.min((now - last) / 1000, .05) : 0;
      last = now;
      if (!reduced.matches) {
        time += dt;
        smoothScroll += (targetScroll - smoothScroll) * (1 - Math.exp(-3 * dt));
      }
      ctx.clearRect(0, 0, width, height);
      const dark = document.documentElement.dataset.theme === 'dark';
      const color = dark ? '138,168,206' : '93,128,170';
      const spacing = width < 650 ? 13 : 11;
      const lineCount = Math.ceil(height / spacing) + 16;
      const amplitude = Math.min(height, 1000);
      for (let i = 0; i < lineCount; i++) {
        const band = i / lineCount;
        const phaseA = time * .27 + smoothScroll * .00035 + band * 1.2;
        const phaseB = time * .17 - smoothScroll * .0002 + band * 1.7;
        const sa = Math.sin(phaseA), ca = Math.cos(phaseA);
        const sb = Math.sin(phaseB), cb = Math.cos(phaseB);
        const emergence = reduced.matches ? 1 : .88 + .12 * Math.sin(time * .3 + band * 3);
        ctx.beginPath();
        for (let j = 0; j < sampleCount; j++) {
          const first = sinFirst[j] * ca + cosFirst[j] * sa;
          const second = sinSecond[j] * cb - cosSecond[j] * sb;
          const wave = (first * .072 + second * .03) * amplitude * envelope[j];
          const y = (i - 8) * spacing + landscape[j] * (.6 + band * .4) + wave;
          const x = Math.min(j * step, width);
          if (j === 0) ctx.moveTo(x, y);
          else ctx.lineTo(x, y);
        }
        ctx.strokeStyle = `rgba(${color},${(.10 + (i % 7) * .011) * emergence})`;
        ctx.lineWidth = .9;
        ctx.stroke();
      }
      const dustColors = dark ? ['243,247,252', '138,168,206', '121,188,255'] : ['14,23,36', '93,128,170', '63,119,189'];
      const pathX = pointer.x - pointer.previousX, pathY = pointer.y - pointer.previousY;
      const pathLength = pathX * pathX + pathY * pathY;
      const damping = Math.pow(.06, dt);
      for (const particle of dust) {
        if (!reduced.matches) {
          const driftX = Math.sin(time * .7 + particle.phase);
          const driftY = Math.cos(time * .6 + particle.phase);
          particle.vx += (particle.tx + driftX * 14 - particle.x) * 2 * dt;
          particle.vy += (particle.ty + driftY * 14 - particle.y) * 2 * dt;
          if (pointer.active) {
            const along = pathLength ? Math.max(0, Math.min(1, ((particle.x - pointer.previousX) * pathX + (particle.y - pointer.previousY) * pathY) / pathLength)) : 0;
            const dx = particle.x - (pointer.previousX + along * pathX);
            const dy = particle.y - (pointer.previousY + along * pathY);
            const distanceSquared = dx * dx + dy * dy;
            if (distanceSquared > 1 && distanceSquared < 10000) {
              const distance = Math.sqrt(distanceSquared);
              const force = (1 - distance / 100) * 750;
              particle.vx += dx / distance * force * dt;
              particle.vy += dy / distance * force * dt;
            }
          }
          particle.vx *= damping;
          particle.vy *= damping;
          particle.x += particle.vx * dt;
          particle.y += particle.vy * dt;
        }
        ctx.fillStyle = `rgba(${dustColors[particle.shade]},${particle.alpha})`;
        ctx.fillRect(particle.x, particle.y, particle.size * 2, particle.size * 2);
      }
      pointer.previousX = pointer.x; pointer.previousY = pointer.y;
      if (!reduced.matches) raf = requestAnimationFrame(draw);
      else running = false;
    }

    function start(redraw = false) {
      if (document.hidden) {
        cancelAnimationFrame(raf);
        running = false;
        return;
      }
      if (!running || redraw) {
        cancelAnimationFrame(raf);
        last = 0;
        running = true;
        raf = requestAnimationFrame(draw);
      }
    }
    function onResize() { resize(); start(true); }
    function onScroll() { targetScroll = window.scrollY; }
    function onPointer(event: PointerEvent) {
      if (event.pointerType !== 'mouse') return;
      if (!pointer.active) { pointer.previousX = event.clientX; pointer.previousY = event.clientY; }
      pointer.x = event.clientX; pointer.y = event.clientY; pointer.active = true;
    }
    function onPointerLeave() { pointer.active = false; }
    function onVisibilityChange() { start(true); }
    function onMotionChange() { smoothScroll = targetScroll; start(true); }
    const themeObserver = new MutationObserver(() => { if (reduced.matches) start(true); });
    themeObserver.observe(document.documentElement, { attributes: true, attributeFilter: ['data-theme'] });
    resize();
    start();
    window.addEventListener('resize', onResize);
    window.addEventListener('scroll', onScroll, { passive: true });
    window.addEventListener('pointermove', onPointer, { passive: true });
    document.addEventListener('pointerleave', onPointerLeave);
    document.addEventListener('visibilitychange', onVisibilityChange);
    reduced.addEventListener('change', onMotionChange);
    return () => {
      cancelAnimationFrame(raf);
      themeObserver.disconnect();
      window.removeEventListener('resize', onResize);
      window.removeEventListener('scroll', onScroll);
      window.removeEventListener('pointermove', onPointer);
      document.removeEventListener('pointerleave', onPointerLeave);
      document.removeEventListener('visibilitychange', onVisibilityChange);
      reduced.removeEventListener('change', onMotionChange);
    };
  }, []);

  return <canvas ref={ref} className="global-wave-background" aria-hidden="true" />;
}
