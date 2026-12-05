import { useEffect, useMemo, useRef, useState } from "react";
import { Icon, Sheet } from "./ui";

export interface Command { id: string; label: string; icon: string; run: () => void }

export default function Palette({ open, onClose, commands }: { open: boolean; onClose: () => void; commands: Command[] }) {
  const [q, setQ] = useState("");
  const [hot, setHot] = useState(0);
  const input = useRef<HTMLInputElement>(null);
  const list = useMemo(() => commands.filter((c) => c.label.toLowerCase().includes(q.toLowerCase())), [commands, q]);
  useEffect(() => { if (open) { setQ(""); setHot(0); setTimeout(() => input.current?.focus(), 30); } }, [open]);
  const run = (c?: Command) => { if (c) { onClose(); c.run(); } };
  return (
    <Sheet open={open} onClose={onClose} title="Comandos">
      <input ref={input} value={q} onChange={(e) => { setQ(e.target.value); setHot(0); }} placeholder="Escreve um comando…" aria-label="Comando"
        onKeyDown={(e) => {
          if (e.key === "ArrowDown") { e.preventDefault(); setHot((h) => Math.min(h + 1, list.length - 1)); }
          if (e.key === "ArrowUp") { e.preventDefault(); setHot((h) => Math.max(h - 1, 0)); }
          if (e.key === "Enter") run(list[hot]);
        }} />
      <ul style={{ listStyle: "none", margin: 0, padding: 0 }}>
        {list.map((c, i) => <li key={c.id}><button className={`btn ${i === hot ? "primary" : ""}`} style={{ width: "100%", justifyContent: "flex-start", marginBottom: 6 }} onMouseEnter={() => setHot(i)} onClick={() => run(c)}><Icon name={c.icon} size={16} /> {c.label}</button></li>)}
        {list.length === 0 && <li className="muted">Sem resultados.</li>}
      </ul>
    </Sheet>
  );
}
