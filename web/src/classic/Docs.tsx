import { motion } from "motion/react";
import { useCallback, useEffect, useRef, useState } from "react";
import { api, peek } from "../api";
import Chat from "./Chat";
import { toast } from "./drafts";
import { EnginePicker, useEngine } from "./engine";
import { Empty, Icon, Spinner, spring } from "./ui";

interface Doc { id: string; name: string; ext: string; units: number; ocr_units: number; tags: string[]; engine: "gemini" | "ollama" }

export default function Docs() {
  const [engine] = useEngine();
  const [docs, setDocs] = useState<Doc[] | null>(() => peek<Doc[]>("/api/docs"));
  const [sel, setSel] = useState<string[]>([]);
  const [over, setOver] = useState(false);
  const [busy, setBusy] = useState(false);
  const input = useRef<HTMLInputElement>(null);
  const load = useCallback(() => api<Doc[]>("/api/docs").then(setDocs).catch((e) => toast(e.message)), []);
  useEffect(() => { load(); }, [load]);
  useEffect(() => { setSel((s) => s.filter((id) => docs?.find((d) => d.id === id)?.engine === engine)); }, [engine, docs]);

  async function upload(files: FileList | File[]) {
    if (!files.length) return;
    setBusy(true);
    const form = new FormData();
    form.append("provider", engine);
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
  async function move(d: Doc) {
    if (engine === "gemini" && !confirm(`“${d.name}” deixa de ser privado: o texto passa a ser enviado ao Gemini (Google). Continuar?`)) return;
    setBusy(true);
    try { await api(`/api/docs/${d.id}/reindex`, { body: { provider: engine } }); await load(); toast(`Reindexado com ${engine === "ollama" ? "o Ollama (local)" : "o Gemini"}`); }
    catch (e: any) { toast(e.message); } finally { setBusy(false); }
  }
  const toggle = (d: Doc) => d.engine === engine && setSel((s) => (s.includes(d.id) ? s.filter((x) => x !== d.id) : [...s, d.id]));

  return (
    <div className="page">
      <div className="stack"><h1>Documentos</h1><p className="muted">Cifrados no teu computador. Escolhe o motor antes de adicionar ficheiros e antes de conversar: um ficheiro indexado com o Ollama nunca sai do teu PC.</p>
        <EnginePicker label="Motor para novos ficheiros e conversa" /></div>
      <div className={`drop ${over ? "over" : ""}`} onDragOver={(e) => { e.preventDefault(); setOver(true); }} onDragLeave={() => setOver(false)}
        onDrop={(e) => { e.preventDefault(); setOver(false); upload(e.dataTransfer.files); }}>
        <input ref={input} type="file" multiple hidden accept=".pdf,.docx,.xlsx,.txt,.md,.png,.jpg,.jpeg" onChange={(e) => e.target.files && upload(e.target.files)} />
        <button className="btn" onClick={() => input.current?.click()} disabled={busy}>{busy ? <Spinner /> : <Icon name="upload" size={16} />} Adicionar com {engine === "ollama" ? "Ollama (privado)" : "Gemini"}</button>
        <p className="small" style={{ marginTop: 8 }}>PDF, Word, Excel, texto ou imagens. Também podes largar aqui.</p>
      </div>
      {docs === null ? <div className="skeleton" style={{ height: 120 }} /> : docs.length === 0 ? <Empty icon="docs" title="Ainda sem documentos" hint="Adiciona um PDF para começares a fazer perguntas." /> : (
        <div>
          {docs.map((d, i) => {
            const usable = d.engine === engine;
            return (
              <motion.div key={d.id} className={`doc ${sel.includes(d.id) ? "sel" : ""} ${usable ? "" : "off"}`} initial={{ opacity: 0, y: 6 }} animate={{ opacity: usable ? 1 : 0.4, y: 0 }} transition={{ ...spring, delay: i * 0.03 }}
                onClick={() => toggle(d)} role="checkbox" aria-checked={sel.includes(d.id)} aria-disabled={!usable} tabIndex={0} onKeyDown={(e) => (e.key === " " || e.key === "Enter") && toggle(d)}>
                <span className={`check ${sel.includes(d.id) ? "on" : ""}`}><Icon name="check" size={13} /></span>
                <div style={{ flex: "1 1 140px", minWidth: 0 }}><strong style={{ fontWeight: 550, overflowWrap: "anywhere" }}>{d.name}</strong>
                  <div className="muted small">{d.units} {d.ext === "xlsx" ? "folhas" : "páginas"}{d.ocr_units ? ` · ${d.ocr_units} por OCR` : ""}</div></div>
                <span className={`tag ${d.engine === "ollama" ? "ok" : "baixa"}`}>{d.engine === "ollama" ? "privado" : "gemini"}</span>
                {!usable && <button className="btn reindex" style={{ opacity: 1 }} onClick={(e) => { e.stopPropagation(); move(d); }} disabled={busy}>Reindexar para {engine === "ollama" ? "Ollama" : "Gemini"}</button>}
                <button className="icon-btn" onClick={(e) => { e.stopPropagation(); remove(d); }} aria-label={`Apagar ${d.name}`}><Icon name="trash" size={16} /></button>
              </motion.div>
            );
          })}
        </div>
      )}
      {sel.length > 0 && <Chat key={sel.join(",") + engine} endpoint="/api/docs/chat" extra={{ doc_ids: sel, provider: engine }} placeholder={`Pergunta sobre ${sel.length} documento${sel.length > 1 ? "s" : ""} (${engine === "ollama" ? "Ollama" : "Gemini"})…`} />}
    </div>
  );
}
