import { motion } from "motion/react";
import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "./api";
import Chat from "./Chat";
import { toast } from "./drafts";
import { Empty, Icon, Spinner, spring } from "./ui";

interface Doc { id: string; name: string; ext: string; units: number; ocr_units: number; tags: string[]; usable: boolean }

export default function Docs() {
  const [docs, setDocs] = useState<Doc[] | null>(null);
  const [sel, setSel] = useState<string[]>([]);
  const [over, setOver] = useState(false);
  const [busy, setBusy] = useState(false);
  const input = useRef<HTMLInputElement>(null);
  const load = useCallback(() => api<Doc[]>("/api/docs").then(setDocs).catch((e) => toast(e.message)), []);
  useEffect(() => { load(); }, [load]);

  async function upload(files: FileList | File[]) {
    if (!files.length) return;
    setBusy(true);
    const form = new FormData();
    [...files].forEach((f) => form.append("files", f));
    try {
      const r = await api("/api/docs", { form });
      r.errors.forEach((x: any) => toast(`${x.name}: ${x.error}`));
      setSel((s) => [...s, ...r.added.map((d: Doc) => d.id)]);
      await load();
    } catch (e: any) { toast(e.message); } finally { setBusy(false); }
  }
  async function remove(d: Doc) {
    await api(`/api/docs/${d.id}`, { method: "DELETE" });
    setSel((s) => s.filter((x) => x !== d.id)); load();
  }
  const toggle = (id: string) => setSel((s) => (s.includes(id) ? s.filter((x) => x !== id) : [...s, id]));

  return (
    <div className="page">
      <div className="page-head"><div><h1>Documentos</h1><p className="muted">Cifrados no teu computador. Escolhe quais entram na conversa.</p></div></div>
      <div className={`drop ${over ? "over" : ""}`} onDragOver={(e) => { e.preventDefault(); setOver(true); }} onDragLeave={() => setOver(false)}
        onDrop={(e) => { e.preventDefault(); setOver(false); upload(e.dataTransfer.files); }}>
        <input ref={input} type="file" multiple hidden accept=".pdf,.docx,.xlsx,.txt,.md,.png,.jpg,.jpeg" onChange={(e) => e.target.files && upload(e.target.files)} />
        <button className="btn" onClick={() => input.current?.click()} disabled={busy}>{busy ? <Spinner /> : <Icon name="upload" size={16} />} Adicionar ficheiros</button>
        <p className="small" style={{ marginTop: 8 }}>PDF, Word, Excel, texto ou imagens. Também podes largar aqui.</p>
      </div>
      {docs === null ? <div className="skeleton" style={{ height: 120 }} /> : docs.length === 0 ? <Empty icon="docs" title="Ainda sem documentos" hint="Adiciona um PDF para começares a fazer perguntas." /> : (
        <div className="stack">
          {docs.map((d, i) => (
            <motion.div key={d.id} className={`doc ${sel.includes(d.id) ? "sel" : ""}`} initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} transition={{ ...spring, delay: i * 0.03 }} onClick={() => toggle(d.id)} role="checkbox" aria-checked={sel.includes(d.id)} tabIndex={0}
              onKeyDown={(e) => (e.key === " " || e.key === "Enter") && toggle(d.id)}>
              <span className={`check ${sel.includes(d.id) ? "on" : ""}`}><Icon name="check" size={14} /></span>
              <div style={{ flex: 1, minWidth: 0 }}><strong style={{ overflowWrap: "anywhere" }}>{d.name}</strong>
                <div className="muted small">{d.units} {d.ext === "xlsx" ? "folhas" : "páginas"}{d.ocr_units ? ` · ${d.ocr_units} lidas por OCR` : ""}{!d.usable ? " · precisa de reindexar" : ""}</div></div>
              <button className="icon-btn" onClick={(e) => { e.stopPropagation(); remove(d); }} aria-label={`Apagar ${d.name}`}><Icon name="trash" size={16} /></button>
            </motion.div>
          ))}
        </div>
      )}
      {sel.length > 0 && <Chat key={sel.join(",")} endpoint="/api/docs/chat" extra={{ doc_ids: sel }} placeholder={`Pergunta sobre ${sel.length} documento${sel.length > 1 ? "s" : ""}…`} />}
    </div>
  );
}
