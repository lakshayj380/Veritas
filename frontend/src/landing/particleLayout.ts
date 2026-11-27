export interface ParticleSlot {
  left: number;
  top: number;
  width: number;
  height: number;
}

export interface ParticleLayoutInput {
  left: number;
  top: number;
  width: number;
  height: number;
  scrollY: number;
  viewportWidth: number;
  viewportHeight: number;
  reducedMotion: boolean;
  finalSlot?: ParticleSlot;
}

export interface ParticleLayout {
  x: number;
  y: number;
  scale: number;
  progress: number;
  endProgress: number;
}

/** Move the hero's canvas into a smaller ornament, then restore it beside the final call to action. */
export function getParticleLayout(input: ParticleLayoutInput): ParticleLayout {
  const { left, top, width, height, scrollY, viewportWidth, viewportHeight, reducedMotion, finalSlot } = input;
  if (reducedMotion || width <= 0 || height <= 0) {
    return { x: left, y: top, scale: 1, progress: 0, endProgress: 0 };
  }

  const start = Math.max(0, top + scrollY - viewportHeight * 0.7);
  const distance = Math.max(560, viewportHeight * 1.6);
  const progress = Math.min(1, Math.max(0, (scrollY - start) / distance));
  const eased = progress * progress * (3 - 2 * progress);
  const smallWidth = Math.min(width, viewportWidth < 650 ? 160 : 270);
  const smallScale = smallWidth / width;
  const targetX = Math.max(0, viewportWidth - smallWidth - 18);
  const targetY = Math.max(0, viewportHeight - height * smallScale - 18);
  const smallX = left + (targetX - left) * eased;
  const smallY = top + (targetY - top) * eased;
  const currentScale = 1 + (smallScale - 1) * eased;

  if (!finalSlot || finalSlot.width <= 0 || finalSlot.height <= 0) {
    return { x: smallX, y: smallY, scale: currentScale, progress, endProgress: 0 };
  }

  const rawEnd = Math.min(1, Math.max(0, (viewportHeight * .95 - finalSlot.top) / Math.max(200, viewportHeight * .55)));
  const endProgress = rawEnd * rawEnd * (3 - 2 * rawEnd);
  const finalX = finalSlot.left + finalSlot.width / 2 - width / 2;
  const finalY = finalSlot.top + finalSlot.height / 2 - height * .52;
  return {
    x: smallX + (finalX - smallX) * endProgress,
    y: smallY + (finalY - smallY) * endProgress,
    scale: currentScale + (1 - currentScale) * endProgress,
    progress,
    endProgress,
  };
}

/** Ease the visible canvas toward its scroll position without snapping on fast scrolls. */
export function smoothParticleLayout(current: ParticleLayout, target: ParticleLayout, seconds: number): ParticleLayout {
  const amount = 1 - Math.exp(-2.6 * Math.max(0, Math.min(seconds, .05)));
  return {
    x: current.x + (target.x - current.x) * amount,
    y: current.y + (target.y - current.y) * amount,
    scale: current.scale + (target.scale - current.scale) * amount,
    progress: current.progress + (target.progress - current.progress) * amount,
    endProgress: current.endProgress + (target.endProgress - current.endProgress) * amount,
  };
}
