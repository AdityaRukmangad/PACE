"use client";
import { useEffect, useRef, useState, type ReactNode } from "react";

/** Width of a container, tracked with ResizeObserver. */
export function useWidth<T extends HTMLElement>() {
  const ref = useRef<T>(null);
  const [w, setW] = useState(0);
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const ro = new ResizeObserver(([e]) => setW(Math.floor(e.contentRect.width)));
    ro.observe(el);
    return () => ro.disconnect();
  }, []);
  return [ref, w] as const;
}

export type TipLine = [string, string?, string?];
export type Tip = { x: number; y: number; lines: TipLine[] } | null;

/** A tooltip kept inside its chart's box. */
export function useTip() {
  const box = useRef<HTMLDivElement>(null);
  const [tip, setTip] = useState<Tip>(null);
  const show = (ev: { clientX: number; clientY: number }, lines: TipLine[]) => {
    const r = box.current?.getBoundingClientRect();
    if (!r) return;
    let x = ev.clientX - r.left + 14;
    const y = ev.clientY - r.top + 14;
    if (x + 240 > r.width) x = Math.max(0, ev.clientX - r.left - 254);
    setTip({ x, y, lines });
  };
  const hide = () => setTip(null);
  const node = tip ? (
    <div className="tip" style={{ left: tip.x, top: tip.y }}>
      {tip.lines.map(([k, v, cls], i) => (
        <div key={i}>
          {k && <b>{k}</b>}
          {v !== undefined && <span className={cls}>{k ? " " : ""}{v}</span>}
        </div>
      ))}
    </div>
  ) : null;
  return { box, show, hide, node };
}

export function Card({ title, sub, children, wide, id }: {
  title?: ReactNode; sub?: ReactNode; children: ReactNode; wide?: boolean; id?: string;
}) {
  return (
    <section className={"card" + (wide ? " wide" : "")} id={id}>
      {title && <h3>{title}</h3>}
      {sub && <p className="sub">{sub}</p>}
      {children}
    </section>
  );
}

export function Legend({ items }: { items: { key: string; label: string; color: string }[] }) {
  return (
    <div className="legend">
      {items.map((i) => (
        <span key={i.key} className="pill"><i className="swatch" style={{ background: i.color }} />{i.label}</span>
      ))}
    </div>
  );
}
