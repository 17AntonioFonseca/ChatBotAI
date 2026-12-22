import { AnimatePresence, motion } from "motion/react";
import { type ReactNode, useEffect } from "react";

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
  link: "M10 14a4 4 0 0 0 5.7 0l3-3a4 4 0 0 0-5.7-5.7l-1 1M14 10a4 4 0 0 0-5.7 0l-3 3a4 4 0 0 0 5.7 5.7l1-1",
};

export function Icon({ name, size = 20 }: { name: string; size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" aria-hidden>
      <path d={PATHS[name] ?? ""} />
    </svg>
  );
}

export const spring = { type: "spring", stiffness: 380, damping: 32, mass: 0.8 } as const;

/** Ecrã que entra de baixo (telemóvel) ou do centro (computador). */
export function Sheet({ open, onClose, title, children }: { open: boolean; onClose: () => void; title: string; children: ReactNode }) {
  useEffect(() => {
    if (!open) return;
    const h = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", h);
    return () => window.removeEventListener("keydown", h);
  }, [open, onClose]);
  return (
    <AnimatePresence>
      {open && (
        <motion.div className="scrim" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} transition={{ duration: 0.18 }} onClick={onClose}>
          <motion.div className="sheet" role="dialog" aria-label={title} initial={{ y: 40, opacity: 0, scale: 0.98 }} animate={{ y: 0, opacity: 1, scale: 1 }} exit={{ y: 30, opacity: 0 }} transition={spring} onClick={(e) => e.stopPropagation()}>
            <header><h2>{title}</h2><button className="icon-btn" onClick={onClose} aria-label="Fechar"><Icon name="close" /></button></header>
            {children}
          </motion.div>
        </motion.div>
      )}
    </AnimatePresence>
  );
}

export function Empty({ icon, title, hint, children }: { icon: string; title: string; hint?: string; children?: ReactNode }) {
  return (
    <motion.div className="empty" initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} transition={spring}>
      <div className="empty-icon"><Icon name={icon} size={26} /></div>
      <strong>{title}</strong>
      {hint && <p>{hint}</p>}
      {children}
    </motion.div>
  );
}

export function Spinner() { return <span className="spinner" role="status" aria-label="A carregar" />; }

export const KIND_COLOR: Record<string, string> = { aula: "#7c8cff", reunião: "#f59e0b", entrega: "#ef4444", consulta: "#14b8a6", treino: "#22c55e", tarefa: "#a78bfa", pessoal: "#94a3b8" };
