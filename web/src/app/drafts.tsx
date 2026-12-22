import { useState } from "react";
import { type Draft, api, hhmm } from "../api";
import { Icon, KIND_COLOR, Sheet, Spinner } from "./ui";

export const toast = (text: string) => window.dispatchEvent(new CustomEvent("dc:toast", { detail: text }));
const KINDS = ["aula", "reunião", "entrega", "consulta", "treino", "tarefa", "pessoal"];

/** Rascunhos vindos de texto livre: editáveis e só gravados quando o utilizador confirma. */
export function DraftReview({ drafts, warnings = [], onClose, onSaved }: { drafts: Draft[]; warnings?: string[]; onClose: () => void; onSaved: () => void }) {
  const [items, setItems] = useState<Draft[]>(drafts);
  const [busy, setBusy] = useState(false);
  const set = (i: number, patch: Partial<Draft>) => setItems((xs) => xs.map((x, j) => (j === i ? { ...x, ...patch } : x)));
  async function save() {
    setBusy(true);
    try {
      for (const d of items) await api("/api/agenda/events", { body: d });
      toast(items.length === 1 ? "Evento guardado" : `${items.length} eventos guardados`);
      onSaved();
      onClose();
    } catch (e: any) { toast(e.message); } finally { setBusy(false); }
  }
  return (
    <Sheet open onClose={onClose} title="Confirmar eventos">
      {warnings.map((w) => <p key={w} className="error">{w}</p>)}
      {items.length === 0 && <p className="muted">Não encontrei eventos. Tenta dizer o dia e a hora.</p>}
      {items.map((d, i) => (
        <div key={i} className="card stack" style={{ padding: 14 }}>
          <input value={d.title} onChange={(e) => set(i, { title: e.target.value })} aria-label="Título" />
          <div className="row">
            <input type="datetime-local" value={d.start} onChange={(e) => set(i, { start: e.target.value })} aria-label="Início" />
            <input type="time" value={hhmm(d.end)} onChange={(e) => set(i, { end: d.end.slice(0, 11) + e.target.value })} aria-label="Fim" style={{ maxWidth: 120 }} />
          </div>
          <div className="row">
            <select value={d.kind} onChange={(e) => set(i, { kind: e.target.value })}>{KINDS.map((k) => <option key={k}>{k}</option>)}</select>
            {d.rrule && <span className="chip"><Icon name="bolt" size={12} /> repete</span>}
            <button className="icon-btn" onClick={() => setItems((xs) => xs.filter((_, j) => j !== i))} aria-label="Remover"><Icon name="trash" size={16} /></button>
          </div>
        </div>
      ))}
      <button className="btn primary" disabled={!items.length || busy} onClick={save}>{busy ? <Spinner /> : <Icon name="check" size={18} />} Guardar na agenda</button>
    </Sheet>
  );
}

/** Caixa "diz o que queres marcar". */
export function QuickAdd({ onSaved }: { onSaved: () => void }) {
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<{ events: Draft[]; warnings: string[] } | null>(null);
  async function go(e: React.FormEvent) {
    e.preventDefault();
    if (!text.trim()) return;
    setBusy(true);
    try { setResult(await api("/api/agenda/parse", { body: { text } })); } catch (err: any) { toast(err.message); } finally { setBusy(false); }
  }
  return (
    <>
      <form onSubmit={go} className="row">
        <input value={text} onChange={(e) => setText(e.target.value)} placeholder="Ex.: aulas de CSO às terças e quintas, 10h–12h, até 18 de dezembro" aria-label="Marcar na agenda" />
        <button className="btn primary" disabled={busy || !text.trim()}>{busy ? <Spinner /> : <Icon name="plus" size={18} />}</button>
      </form>
      {result && <DraftReview drafts={result.events} warnings={result.warnings} onClose={() => { setResult(null); setText(""); }} onSaved={onSaved} />}
    </>
  );
}

export const colorOf = (kind: string) => KIND_COLOR[kind] ?? KIND_COLOR.pessoal;
