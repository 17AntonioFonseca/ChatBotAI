import { motion } from "motion/react";
import { useCallback, useEffect, useState } from "react";
import { type Occ, type Task, api, fmtDay, hhmm, iso, minutesLabel, peek } from "../api";
import { QuickAdd, colorOf, toast } from "./drafts";
import InstallCard from "./Install";
import { Empty, Icon, spring } from "./ui";

interface TodayData {
  events: Occ[]; next_event: Occ | null; tasks: Task[]; free_minutes: number;
  training: { has_data: boolean; days_since_last?: number; alerts?: { title: string; detail: string; severity: string }[]; forgotten?: [string, number][] };
}

const greet = () => { const h = new Date().getHours(); return h < 6 ? "Boa noite" : h < 13 ? "Bom dia" : h < 20 ? "Boa tarde" : "Boa noite"; };

export default function Today({ go }: { go: (tab: string) => void }) {
  const [d, setD] = useState<TodayData | null>(() => peek<TodayData>("/api/today"));
  const load = useCallback(() => api<TodayData>("/api/today").then(setD).catch((e) => toast(e.message)), []);
  useEffect(() => { load(); }, [load]);

  async function toggle(t: Task) {
    setD((x) => x && { ...x, tasks: x.tasks.filter((y) => y.id !== t.id) });
    await api(`/api/agenda/tasks/${t.id}`, { method: "PUT", body: { ...t, done: true } }).then(() => toast("Tarefa concluída")).catch((e) => { toast(e.message); load(); });
  }

  if (!d) return <div className="page"><div className="skeleton" style={{ height: 56 }} /><div className="skeleton" style={{ height: 180 }} /><div className="skeleton" style={{ height: 140 }} /></div>;
  const t = d.training;
  const line = d.next_event ? `A seguir: ${d.next_event.title} às ${hhmm(d.next_event.start)}.` : d.events.length ? "Já não tens mais compromissos hoje." : "Dia livre. Aproveita.";
  return (
    <motion.div className="page" initial="h" animate="s" variants={{ s: { transition: { staggerChildren: 0.06 } } }}>
      {[
        <div key="h"><p className="muted">{fmtDay(new Date())}</p><h1 className="hero">{greet()}.<br /><span className="muted">{line}</span></h1></div>,
        <InstallCard key="i" />,
        <QuickAdd key="q" onSaved={load} />,
        <div key="s" className="grid">
          <div className="card stat"><span className="muted small">Compromissos</span><b>{d.events.length}</b></div>
          <div className="card stat"><span className="muted small">Tarefas para hoje</span><b>{d.tasks.length}</b></div>
          <div className="card stat"><span className="muted small">Tempo livre</span><b>{minutesLabel(d.free_minutes)}</b></div>
        </div>,
        <div key="e" className="card stack">
          <div className="row between"><h3>Hoje</h3><button className="btn" onClick={() => go("agenda")}>Agenda</button></div>
          {d.events.length === 0 ? <Empty icon="today" title="Nada marcado" hint="Escreve em cima o que queres marcar e eu trato do resto." /> :
            d.events.map((o) => (
              <div className="event" key={o.event_id + o.start}>
                <span className="time">{hhmm(o.start)}<br />{hhmm(o.end)}</span>
                <span className="bar" style={{ background: colorOf(o.kind) }} />
                <div><strong>{o.title}</strong><div className="muted small">{o.kind}</div></div>
              </div>))}
        </div>,
        <div key="t" className="card stack">
          <h3>Tarefas</h3>
          {d.tasks.length === 0 ? <p className="muted">Sem tarefas para hoje.</p> : d.tasks.map((x) => (
            <button key={x.id} className="task" onClick={() => toggle(x)}>
              <span className="check"><Icon name="check" size={14} /></span>
              <span>{x.title}{x.due && x.due < iso(new Date()) && <span className="chip" style={{ marginLeft: 8, color: "var(--bad)" }}>atrasada</span>}</span>
            </button>))}
        </div>,
        <div key="w" className="card stack">
          <div className="row between"><h3>Treino</h3><button className="btn" onClick={() => go("treino")}>Abrir</button></div>
          {!t.has_data ? <p className="muted">Importa o export da Hevy para ver alertas e um plano ajustado à tua agenda.</p> : (
            <>
              <p>Último treino há <strong>{t.days_since_last} dias</strong>.</p>
              {t.alerts?.map((a) => <div key={a.title} className={`alert ${a.severity}`}><div><strong>{a.title}</strong><div className="muted small">{a.detail}</div></div></div>)}
            </>
          )}
        </div>,
      ].map((el) => <motion.div key={el.key} className="block" variants={{ h: { opacity: 0, y: 14 }, s: { opacity: 1, y: 0, transition: spring } }}>{el}</motion.div>)}
    </motion.div>
  );
}
