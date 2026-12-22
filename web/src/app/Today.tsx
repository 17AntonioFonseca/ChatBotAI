import { AnimatePresence, motion } from "motion/react";
import { lazy, useCallback, useEffect, useMemo, useRef, useState } from "react";
import { type Occ, type Task, api, fmtDay, hhmm, iso, minutesLabel, peek } from "../api";
import { QuickAdd, colorOf, toast } from "./drafts";
import InstallCard from "./Install";
import Scene from "./Scene";
import { Hero, Icon, Reveal, spring, useThrough } from "./ui";

const DayDial = lazy(() => import("./three/DayDial"));

interface TodayData {
  events: Occ[]; next_event: Occ | null; tasks: Task[]; free_minutes: number;
  training: { has_data: boolean; days_since_last?: number; alerts?: { title: string; detail: string; severity: string }[]; forgotten?: [string, number][] };
}

const greet = () => { const h = new Date().getHours(); return h < 6 ? "Boa noite" : h < 13 ? "Bom dia" : h < 20 ? "Boa tarde" : "Boa noite"; };
const idOf = (o: Occ) => o.event_id + o.start;
/** Hora do dia em decimal; o que começa ontem ou acaba amanhã é cortado à meia-noite. */
const hour = (s: string, day: string) => (s.slice(0, 10) < day ? 0 : s.slice(0, 10) > day ? 24 : Number(s.slice(11, 13)) + Number(s.slice(14, 16)) / 60);

/** O dia como um relógio de 24 horas: cada arco é um compromisso, o ponto é agora. */
function Dial({ d }: { d: TodayData }) {
  const box = useRef<HTMLDivElement>(null), labels = useRef<(HTMLElement | null)[]>([]);
  const scroll = useThrough(box);
  const [active, setActive] = useState<string | null>(null);
  const [now, setNow] = useState(() => new Date());
  useEffect(() => { const t = setInterval(() => setNow(new Date()), 60_000); return () => clearInterval(t); }, []);
  const day = iso(now);
  const arcs = useMemo(() => d.events.map((o) => ({ id: idOf(o), from: hour(o.start, day), to: hour(o.end, day), color: colorOf(o.kind) })), [d.events, day]);
  const o = d.events.find((e) => idOf(e) === active);
  return (
    <div ref={box} className="dial-box">
      <Scene className="dial" label={`O dia em 24 horas, com ${d.events.length} compromissos`}
        overlay={<>
          {["0h", "6h", "12h", "18h"].map((t, i) => <span key={t} className="tag3d" ref={(el) => { labels.current[i] = el; }}>{t}</span>)}
          <div className="dial-center">{o ? <><b>{hhmm(o.start)}–{hhmm(o.end)}</b><span>{o.title}</span></> : <><b>{now.toLocaleTimeString("pt-PT", { hour: "2-digit", minute: "2-digit" })}</b><span>{minutesLabel(d.free_minutes)} livres</span></>}</div>
        </>}>
        {(live) => <DayDial live={live} arcs={arcs} now={now.getHours() + now.getMinutes() / 60} active={active} onActive={setActive} scroll={scroll} labels={labels} />}
      </Scene>
    </div>
  );
}

export default function Today({ go }: { go: (tab: string) => void }) {
  const [d, setD] = useState<TodayData | null>(() => peek<TodayData>("/api/today"));
  const load = useCallback(() => api<TodayData>("/api/today").then(setD).catch((e) => toast(e.message)), []);
  useEffect(() => { load(); }, [load]);

  async function toggle(t: Task) {
    setD((x) => x && { ...x, tasks: x.tasks.filter((y) => y.id !== t.id) });
    await api(`/api/agenda/tasks/${t.id}`, { method: "PUT", body: { ...t, done: true } }).then(() => toast("Tarefa concluída")).catch((e) => { toast(e.message); load(); });
  }

  if (!d) return <><div className="skeleton" style={{ height: 320 }} /><div className="skeleton" style={{ height: 120 }} /></>;
  const t = d.training, now = new Date().toTimeString().slice(0, 5), today = iso(new Date());
  const line = d.next_event ? `A seguir: ${d.next_event.title} às ${hhmm(d.next_event.start)}.` : d.events.length ? "Já não tens mais compromissos hoje." : "Dia livre. Aproveita.";
  return (
    <>
      <Hero className="split" title={<>{greet()}.</>} sub={<>{line}<br /><span className="muted">{fmtDay(new Date())}</span></>}><Dial d={d} /></Hero>
      <Reveal><QuickAdd onSaved={load} /></Reveal>
      <InstallCard />

      <Reveal className="figures">
        <div><b>{d.events.length}</b><span>{d.events.length === 1 ? "compromisso" : "compromissos"}</span></div>
        <div><b>{d.tasks.length}</b><span>{d.tasks.length === 1 ? "tarefa para hoje" : "tarefas para hoje"}</span></div>
        <div><b>{minutesLabel(d.free_minutes)}</b><span>de tempo livre</span></div>
      </Reveal>

      <Reveal className="card">
        <div className="card-head"><h2>Compromissos</h2><button className="btn" onClick={() => go("agenda")}>Abrir agenda</button></div>
        {d.events.length === 0 ? <p className="muted">Nada marcado. Escreve em cima o que queres marcar e eu trato do resto.</p> :
          <div className="timeline">{d.events.map((o) => (
            <div className={`event ${o.end.slice(0, 10) === today && hhmm(o.end) < now ? "past" : ""}`} key={idOf(o)} style={{ "--kind": colorOf(o.kind) } as React.CSSProperties}>
              <span className="time">{hhmm(o.start)}<small>{hhmm(o.end)}</small></span>
              <i /><div><strong>{o.title}</strong><span className="muted small">{o.kind}</span></div>
            </div>))}</div>}
      </Reveal>

      <Reveal className="card">
        <h2>Tarefas</h2>
        {d.tasks.length === 0 ? <p className="muted">Sem tarefas para hoje.</p> : <div className="list"><AnimatePresence initial={false}>{d.tasks.map((x) => (
          <motion.button key={x.id} className="task" onClick={() => toggle(x)} exit={{ opacity: 0, height: 0, x: 40 }} transition={spring}>
            <span className="check"><Icon name="check" size={14} /></span><span className="grow">{x.title}</span>
            {x.due && x.due < today && <span className="tag alta">atrasada</span>}
          </motion.button>))}</AnimatePresence></div>}
      </Reveal>

      <Reveal className="card">
        <div className="card-head"><h2>Treino</h2><button className="btn" onClick={() => go("treino")}>Ver análise</button></div>
        {!t.has_data ? <p className="muted">Importa o export da Hevy para ver alertas e um plano ajustado à tua agenda.</p> : <>
          <p className="big">Último treino há <strong>{t.days_since_last} {t.days_since_last === 1 ? "dia" : "dias"}</strong>.</p>
          {t.alerts?.map((a) => <div key={a.title} className="prio"><span className={`tag ${a.severity}`}>{a.severity}</span><div><strong>{a.title}</strong><div className="muted small">{a.detail}</div></div></div>)}
        </>}
      </Reveal>
    </>
  );
}
