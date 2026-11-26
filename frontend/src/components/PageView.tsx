import { useRef, useState, type MouseEvent } from "react";
import { BOX_COLOR, categoryOf, prettyType } from "../lib/entities";

export interface Box {
  id: string;
  page: number;
  rect: [number, number, number, number];
  type: string;
  category?: string;
  state?: string;
}

/** A rendered page with finding boxes overlaid; optional drag-to-add. */
export function PageView({ src, width, height, boxes, onBoxClick, onDraw, activeId, onError }: {
  src: string; width: number; height: number; boxes: Box[]; onBoxClick?: (b: Box) => void;
  onDraw?: (rect: [number, number, number, number]) => void; activeId?: string | null; onError?: () => void;
}) {
  const ref = useRef<HTMLDivElement>(null);
  const [drag, setDrag] = useState<{ x0: number; y0: number; x1: number; y1: number } | null>(null);

  const toPage = (e: MouseEvent) => {
    const r = ref.current!.getBoundingClientRect();
    return { x: ((e.clientX - r.left) / r.width) * width, y: ((e.clientY - r.top) / r.height) * height };
  };

  return (
    <div
      ref={ref}
      className="relative w-full select-none overflow-hidden rounded-lg border border-line bg-surface"
      style={{ aspectRatio: `${width} / ${height}`, cursor: onDraw ? "crosshair" : "default" }}
      onMouseDown={(e) => {
        if (!onDraw || (e.target as HTMLElement).dataset.box) return;
        const p = toPage(e);
        setDrag({ x0: p.x, y0: p.y, x1: p.x, y1: p.y });
      }}
      onMouseMove={(e) => drag && setDrag({ ...drag, ...((p) => ({ x1: p.x, y1: p.y }))(toPage(e)) })}
      onMouseUp={() => {
        if (drag && onDraw && Math.abs(drag.x1 - drag.x0) > 6 && Math.abs(drag.y1 - drag.y0) > 4) {
          onDraw([Math.min(drag.x0, drag.x1), Math.min(drag.y0, drag.y1), Math.max(drag.x0, drag.x1), Math.max(drag.y0, drag.y1)]);
        }
        setDrag(null);
      }}
    >
      <img src={src} onError={onError} loading="lazy" alt="Document page" className="absolute inset-0 h-full w-full" draggable={false} />
      <svg className="absolute inset-0 h-full w-full" viewBox={`0 0 ${width} ${height}`} preserveAspectRatio="none">
        {boxes.map((b) => {
          const color = BOX_COLOR[categoryOf(b.type, b.category)];
          const [x0, y0, x1, y1] = b.rect;
          const rejected = b.state === "rejected";
          const suggestion = b.state === "suggest";
          return (
            <g key={b.id} onClick={() => onBoxClick?.(b)} style={{ cursor: onBoxClick ? "pointer" : "default" }}>
              <rect
                data-box="1"
                x={x0} y={y0} width={x1 - x0} height={y1 - y0}
                fill={rejected || suggestion ? "transparent" : color} fillOpacity={0.14} strokeOpacity={suggestion ? 0.45 : 1}
                stroke={activeId === b.id ? "#1D45BE" : color} strokeWidth={activeId === b.id ? 2.5 : 1.4}
                strokeDasharray={b.state === "pending" || rejected ? "5 3" : suggestion ? "2 3" : undefined}
                vectorEffect="non-scaling-stroke"
              >
                <title>{prettyType(b.type)}{suggestion ? " (suggestion only, not acted on)" : ""}</title>
              </rect>
            </g>
          );
        })}
        {drag && (
          <rect x={Math.min(drag.x0, drag.x1)} y={Math.min(drag.y0, drag.y1)} width={Math.abs(drag.x1 - drag.x0)}
            height={Math.abs(drag.y1 - drag.y0)} fill="#D946EF" fillOpacity={0.15} stroke="#D946EF" strokeWidth={1.5}
            vectorEffect="non-scaling-stroke" />
        )}
      </svg>
    </div>
  );
}
