import { AnimatePresence, type MotionValue, motion, useDragControls, useMotionValue, useReducedMotion, useScroll, useSpring, useTransform } from "motion/react";
import { type ReactNode, type RefObject, createContext, useContext, useEffect, useRef } from "react";
import { createPortal } from "react-dom";

const PATHS: Record<string, string> = {
  today: "M12 3v2m0 14v2M5 12H3m18 0h-2M6.3 6.3 4.9 4.9m14.2 14.2-1.4-1.4M17.7 6.3l1.4-1.4M4.9 19.1l1.4-1.4M12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8Z",
  agenda: "M7 3v3m10-3v3M4 9h16M5 5h14a1 1 0 0 1 1 1v13a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V6a1 1 0 0 1 1-1Z",
  training: "M3 9v6m3-8v10m12-10v10m3-8v6M6 12h12",
  docs: "M7 3h7l5 5v12a1 1 0 0 1-1 1H7a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1Zm7 0v5h5M9 13h6m-6 4h6",
  chat: "M4 5h16a1 1 0 0 1 1 1v10a1 1 0 0 1-1 1h-8l-5 4v-4H4a1 1 0 0 1-1-1V6a1 1 0 0 1 1-1Z",
  plus: "M12 5v14M5 12h14",
  send: "m5 12 14-7-5 14-2-6-7-1Z",
  close: "M6 6l12 12M18 6 6 18",
  check: "m5 12 5 5 9-10",
  search: "m21 21-4.3-4.3M11 18a7 7 0 1 0 0-14 7 7 0 0 0 0 14Z",
  lock: "M7 11V8a5 5 0 0 1 10 0v3M6 11h12a1 1 0 0 1 1 1v8a1 1 0 0 1-1 1H6a1 1 0 0 1-1-1v-8a1 1 0 0 1 1-1Z",
  upload: "M12 16V4m0 0-4 4m4-4 4 4M5 20h14",
  download: "M12 4v12m0 0-4-4m4 4 4-4M5 20h14",
  trash: "M5 7h14M10 7V4h4v3m-6 0 1 13h6l1-13",
  edit: "M4 20h4L19 9l-4-4L4 16v4Zm9.5-13.5 4 4",
  left: "m14 6-6 6 6 6",
  right: "m10 6 6 6-6 6",
  bolt: "M13 3 5 14h6l-1 7 8-11h-6l1-7Z",
  theme: "M12 3a9 9 0 1 0 9 9 7 7 0 0 1-9-9Z",
  layers: "m12 3 9 5-9 5-9-5 9-5Zm-9 9.5 9 5 9-5",
  link: "M10 14a4 4 0 0 0 5.7 0l3-3a4 4 0 0 0-5.7-5.7l-1 1M14 10a4 4 0 0 0-5.7 0l-3 3a4 4 0 0 0 5.7 5.7l1-1",
};

export function Icon({ name, size = 20 }: { name: string; size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" aria-hidden>
      <path d={PATHS[name] ?? ""} />
    </svg>
  );
}

// Sem ressalto por omissão; `flick` é só para o que vem de um gesto com balanço.
export const spring = { type: "spring", bounce: 0, duration: 0.45 } as const;
export const flick = { type: "spring", bounce: 0.18, duration: 0.45 } as const;

/** O elemento que faz scroll: as animações ligadas ao scroll medem-se por ele. */
export const Scroller = createContext<RefObject<HTMLElement | null>>({ current: null });

/** Secção que ganha profundidade ao entrar no ecrã. */
export function Reveal({ children, className = "", delay = 0 }: { children: ReactNode; className?: string; delay?: number }) {
  const root = useContext(Scroller);
  return (
    <motion.section className={className} initial={{ opacity: 0, y: 48, scale: 0.96, rotateX: 9 }} whileInView={{ opacity: 1, y: 0, scale: 1, rotateX: 0 }} viewport={{ root, once: true, amount: 0.12 }}
      transition={{ type: "spring", bounce: 0, duration: 0.8, delay }} style={{ transformPerspective: 1100, transformOrigin: "50% 100%" }}>{children}</motion.section>
  );
}

/** Progresso (0 a 1) de um elemento a atravessar o ecrã; alimenta as cenas 3D. */
export function useThrough(target: RefObject<HTMLElement | null>): MotionValue<number> {
  const container = useContext(Scroller);
  return useScroll({ container, target, offset: ["start end", "end start"] }).scrollYProgress;
}

/** Cabeçalho grande que recua e se dissolve à medida que se desce. */
export function Hero({ title, sub, children, className = "" }: { title: ReactNode; sub?: ReactNode; children?: ReactNode; className?: string }) {
  const container = useContext(Scroller), still = useReducedMotion();
  const { scrollY } = useScroll({ container });
  const y = useTransform(scrollY, [0, 320], [0, still ? 0 : 70]);
  const scale = useTransform(scrollY, [0, 320], [1, still ? 1 : 0.93]);
  const opacity = useTransform(scrollY, [40, 320], [1, still ? 1 : 0]);
  return (
    <header className={`hero ${className}`}>
      <motion.div className="hero-text" style={{ y, scale, opacity }}><h1>{title}</h1>{sub && <p className="lead">{sub}</p>}</motion.div>
      {children}
    </header>
  );
}

/** Cartão que se inclina na direção do rato. No telemóvel fica quieto. */
export function Tilt({ children, className = "", max = 7 }: { children: ReactNode; className?: string; max?: number }) {
  const still = useReducedMotion();
  const x = useMotionValue(0), y = useMotionValue(0);
  const rotateY = useSpring(useTransform(x, [-0.5, 0.5], [-max, max]), { stiffness: 260, damping: 26 });
  const rotateX = useSpring(useTransform(y, [-0.5, 0.5], [max, -max]), { stiffness: 260, damping: 26 });
  return (
    <motion.div className={className} style={{ rotateX, rotateY, transformPerspective: 800 }} onPointerLeave={() => { x.set(0); y.set(0); }}
      onPointerMove={(e) => { if (still || e.pointerType !== "mouse") return; const b = e.currentTarget.getBoundingClientRect(); x.set((e.clientX - b.left) / b.width - 0.5); y.set((e.clientY - b.top) / b.height - 0.5); }}>{children}</motion.div>
  );
}

let sheets = 0;
const pushBack = (n: number) => { sheets += n; document.documentElement.classList.toggle("sheet-open", sheets > 0); };

/** Folha que sobe por cima da app (que recua). No telemóvel puxa-se para baixo para fechar. */
export function Sheet({ open, onClose, title, children }: { open: boolean; onClose: () => void; title: string; children: ReactNode }) {
  const drag = useDragControls();
  const box = useRef<HTMLDivElement>(null), close = useRef(onClose);
  close.current = onClose;
  useEffect(() => {
    if (!open) return;
    const before = document.activeElement as HTMLElement | null;
    pushBack(1);
    if (!box.current?.contains(document.activeElement)) box.current?.focus();
    const h = (e: KeyboardEvent) => {
      if (e.key === "Escape") close.current();
      if (e.key !== "Tab" || !box.current) return;
      const f = [...box.current.querySelectorAll<HTMLElement>("button:not(:disabled), input, select, textarea, a[href]")];
      const first = f[0], last = f[f.length - 1];
      if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last?.focus(); }
      else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first?.focus(); }
    };
    window.addEventListener("keydown", h);
    return () => { pushBack(-1); window.removeEventListener("keydown", h); before?.focus?.({ preventScroll: true }); };
  }, [open]);
  return createPortal(
    <AnimatePresence>
      {open && (
        <motion.div className="scrim" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} transition={{ duration: 0.2 }} onClick={onClose}>
          <motion.div ref={box} tabIndex={-1} className="sheet" role="dialog" aria-modal aria-label={title} initial={{ y: 90, scale: 0.96 }} animate={{ y: 0, scale: 1 }} exit={{ y: 90, scale: 0.97 }} transition={spring}
            drag="y" dragListener={false} dragControls={drag} dragConstraints={{ top: 0, bottom: 0 }} dragElastic={{ top: 0.06, bottom: 0.9 }} onDragEnd={(_, i) => { if (i.offset.y + i.velocity.y * 0.2 > 130) onClose(); }} onClick={(e) => e.stopPropagation()}>
            <header onPointerDown={(e) => { if (!(e.target as HTMLElement).closest("button")) drag.start(e); }}><i className="grab" /><h2>{title}</h2><button className="icon-btn" onClick={onClose} aria-label="Fechar"><Icon name="close" /></button></header>
            {children}
          </motion.div>
        </motion.div>
      )}
    </AnimatePresence>, document.body);
}

export function Empty({ icon, title, hint, children }: { icon: string; title: string; hint?: string; children?: ReactNode }) {
  return <div className="empty"><div className="empty-icon"><Icon name={icon} size={26} /></div><strong>{title}</strong>{hint && <p>{hint}</p>}{children}</div>;
}

export function Spinner() { return <span className="spinner" role="status" aria-label="A carregar" />; }

export const KIND_COLOR: Record<string, string> = { aula: "#7c8cff", reunião: "#f59e0b", entrega: "#ef4444", consulta: "#14b8a6", treino: "#22c55e", tarefa: "#a78bfa", pessoal: "#94a3b8" };
