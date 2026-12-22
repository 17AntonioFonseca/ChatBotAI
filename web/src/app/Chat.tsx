import { AnimatePresence, motion } from "motion/react";
import { useEffect, useRef, useState } from "react";
import { type Draft, stream } from "../api";
import { DraftReview, toast } from "./drafts";
import { Icon, spring } from "./ui";

export interface Msg { role: "user" | "assistant"; content: string; sources?: { file: string; label: string }[]; drafts?: Draft[]; warnings?: string[]; plan?: any; pending?: boolean }

/** Conversa com streaming. `endpoint` decide para onde vai (documentos ou assistente único). */
export default function Chat({ endpoint, extra, placeholder, onSaved, onBusy, onStart, hint }: { endpoint: string; extra?: Record<string, unknown>; placeholder: string; onSaved?: () => void; onBusy?: (b: boolean) => void; onStart?: (s: boolean) => void; hint?: (pick: (text: string) => void) => React.ReactNode }) {
  const [msgs, setMsgs] = useState<Msg[]>([]);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [review, setReview] = useState<Msg | null>(null);
  const chatId = useRef<string | null>(null);
  const end = useRef<HTMLDivElement>(null), field = useRef<HTMLTextAreaElement>(null);
  useEffect(() => { onBusy?.(busy); return () => onBusy?.(false); }, [busy]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { onStart?.(msgs.length > 0); }, [msgs.length > 0]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { if (msgs.length) end.current?.scrollIntoView({ behavior: "smooth", block: "end" }); }, [msgs]);

  async function send(e?: React.FormEvent) {
    e?.preventDefault();
    const q = text.trim();
    if (!q || busy) return;
    const history = msgs.filter((m) => !m.pending).map(({ role, content }) => ({ role, content }));
    setText(""); setBusy(true);
    setMsgs((m) => [...m, { role: "user", content: q }, { role: "assistant", content: "", pending: true }]);
    const patch = (fn: (m: Msg) => Msg) => setMsgs((all) => all.map((m, i) => (i === all.length - 1 ? fn(m) : m)));
    try {
      for await (const ev of stream(endpoint, { question: q, history, chat_id: chatId.current, ...extra })) {
        if (ev.type === "token") patch((m) => ({ ...m, content: m.content + ev.text }));
        else if (ev.type === "sources") patch((m) => ({ ...m, sources: ev.sources }));
        else if (ev.type === "drafts") patch((m) => ({ ...m, drafts: ev.events, warnings: ev.warnings }));
        else if (ev.type === "plan") patch((m) => ({ ...m, plan: ev.plan }));
        else if (ev.type === "error") patch((m) => ({ ...m, content: ev.message }));
        else if (ev.type === "done" && ev.chat_id) chatId.current = ev.chat_id;
      }
    } catch (err: any) { toast(err.message); }
    patch((m) => ({ ...m, pending: false })); setBusy(false);
  }

  return (
    <div className="chat">
      {msgs.length === 0 && hint?.((s) => { setText(s); field.current?.focus(); })}
      <AnimatePresence initial={false}>
        {msgs.map((m, i) => (
          <motion.div key={i} className={`msg ${m.role}`} initial={{ opacity: 0, y: 28, scale: 0.9 }} animate={{ opacity: 1, y: 0, scale: 1 }} transition={spring}>
            <span className={m.pending ? "cursor" : ""}>{m.content || (m.pending ? "" : "…")}</span>
            {m.sources && m.sources.length > 0 && <div className="sources">{m.sources.map((s, j) => <span key={j} className="chip">{s.file} · {s.label}</span>)}</div>}
            {m.drafts && !m.pending && m.drafts.length > 0 && <div style={{ marginTop: 10 }}><button className="btn primary" onClick={() => setReview(m)}>Rever e guardar</button></div>}
            {m.plan?.sessions?.length > 0 && <div className="sources">{m.plan.sessions.map((s: any) => <span className="chip" key={s.start}>{new Date(s.start).toLocaleDateString("pt-PT", { weekday: "short", day: "numeric" })} · {s.title}</span>)}</div>}
          </motion.div>
        ))}
      </AnimatePresence>
      <div ref={end} className="chat-end" />
      <form className="composer" onSubmit={send}>
        <textarea ref={field} rows={1} value={text} placeholder={placeholder} aria-label="Mensagem" onChange={(e) => setText(e.target.value)}
          onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); send(); } }} />
        <button className="send" disabled={busy || !text.trim()} aria-label="Enviar"><Icon name="send" size={18} /></button>
      </form>
      {review?.drafts && <DraftReview drafts={review.drafts} warnings={review.warnings} onClose={() => setReview(null)} onSaved={() => onSaved?.()} />}
    </div>
  );
}
