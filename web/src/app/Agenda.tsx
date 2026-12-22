import { AnimatePresence, type MotionValue, motion, useReducedMotion, useScroll, useTransform } from "motion/react";
import { type ReactNode, useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";
import { type Draft, type Occ, type Task, WD, addDays, api, eventsUrl, hhmm, iso, isoTime, peek, startOfWeek } from "../api";
import { QuickAdd, colorOf, toast } from "./drafts";
import Reminders from "./Reminders";
import { Empty, Hero, Icon, Reveal, Sheet, Spinner, spring } from "./ui";

const KINDS = ["aula", "reunião", "entrega", "consulta", "treino", "tarefa", "pessoal"];

function EventForm({ day, occ, onClose, onSaved }: { day: Date; occ: Occ | null; onClose: () => void; onSaved: () => void }) {
  const [title, setTitle] = useState(occ?.title ?? "");
  const [kind, setKind] = useState(occ?.kind ?? "pessoal");
  const [start, setStart] = useState(occ?.start.slice(0, 16) ?? `${iso(day)}T09:00`);
  const [end, setEnd] = useState(occ ? hhmm(occ.end) : "10:00");
  const [weekly, setWeekly] = useState(false);
  const [busy, setBusy] = useState(false);
  async function save() {
    setBusy(true);
    const body: Draft = { title, kind, start, end: start.slice(0, 11) + end, rrule: weekly ? "FREQ=WEEKLY" : null, reminder_min: 15, notes: "" };
    try {
      if (occ && !occ.recurring) await api(`/api/agenda/events/${occ.event_id}`, { method: "PUT", body });
      else await api("/api/agenda/events", { body });
      onSaved(); onClose();
    } catch (e: any) { toast(e.message); } finally { setBusy(false); }
  }
  async function remove(all: boolean) {
    if (all || !occ?.recurring) await api(`/api/agenda/events/${occ!.event_id}`, { method: "DELETE" });
    else await api(`/api/agenda/events/${occ.event_id}/skip`, { body: { date: occ.start.slice(0, 10) } });
    onSaved(); onClose(); toast("Removido");
  }
  return (
    <Sheet open onClose={onClose} title={occ ? "Evento" : "Novo evento"}>
      <label>Título<input autoFocus value={title} onChange={(e) => setTitle(e.target.value)} /></label>
      <div className="row"><label style={{ flex: 1 }}>Início<input type="datetime-local" value={start} onChange={(e) => setStart(e.target.value)} /></label>
        <label>Fim<input type="time" value={end} onChange={(e) => setEnd(e.target.value)} /></label></div>
      <label>Tipo<select value={kind} onChange={(e) => setKind(e.target.value)}>{KINDS.map((k) => <option key={k}>{k}</option>)}</select></label>
      {!occ && <label className="row" style={{ flexDirection: "row", alignItems: "center" }}><input type="checkbox" checked={weekly} onChange={(e) => setWeekly(e.target.checked)} style={{ width: 18 }} /> Repetir todas as semanas</label>}
      <button className="btn primary" disabled={!title.trim() || busy} onClick={save}>{busy ? <Spinner /> : "Guardar"}</button>
      {occ && <div className="row">
        {occ.recurring && <button className="btn danger" onClick={() => remove(false)}>Só este dia</button>}
        <button className="btn danger" onClick={() => remove(true)}>{occ.recurring ? "Toda a série" : "Apagar"}</button>
      </div>}
    </Sheet>
  );
}

function TaskRow({ t, onToggle, onEdit }: { t: Task; onToggle: (t: Task) => void; onEdit: (t: Task) => void }) {
  return (
    <motion.div layout className="task" initial={{ opacity: 0, height: 0 }} animate={{ opacity: 1, height: "auto" }} exit={{ opacity: 0, height: 0 }} transition={spring}>
      <button className="task" style={{ flex: 1, minWidth: 0, padding: 0, textAlign: "left", color: "inherit" }} onClick={() => onToggle(t)}>
        <span className={`check ${t.done ? "on" : ""}`}><Icon name="check" size={14} /></span>
        <span className={t.done ? "done" : ""}>{t.title}</span>{t.due && <span className="chip">{t.due.slice(8)}/{t.due.slice(5, 7)}</span>}
      </button>
      <button className="icon-btn" onClick={() => onEdit(t)} aria-label={`Editar ${t.title}`}><Icon name="edit" size={16} /></button>
    </motion.div>
  );
}

function TaskEditor({ task, onClose, onSaved }: { task: Task; onClose: () => void; onSaved: () => void }) {
  const [title, setTitle] = useState(task.title);
  const [due, setDue] = useState(task.due ?? iso(new Date()));
  const [busy, setBusy] = useState(false);
  async function save() {
    setBusy(true);
    try { await api(`/api/agenda/tasks/${task.id}`, { method: "PUT", body: { ...task, title: title.trim(), due } }); onSaved(); onClose(); }
    catch (e: any) { toast(e.message); } finally { setBusy(false); }
  }
  async function remove() {
    try { await api(`/api/agenda/tasks/${task.id}`, { method: "DELETE" }); onSaved(); onClose(); toast("Tarefa apagada"); } catch (e: any) { toast(e.message); }
  }
  return (
    <Sheet open onClose={onClose} title="Editar tarefa">
      <label>Título<input autoFocus value={title} onChange={(e) => setTitle(e.target.value)} /></label>
      <label>Data limite<input type="date" value={due} onChange={(e) => setDue(e.target.value)} /></label>
      <button className="btn primary" disabled={!title.trim() || !due || busy} onClick={save}>{busy ? <Spinner /> : "Guardar"}</button>
      <button className="btn danger" onClick={remove}>Apagar</button>
    </Sheet>
  );
}

function groupTasks(tasks: Task[], today: Date) {
  const t0 = iso(today), t1 = iso(addDays(today, 7));
  const open = tasks.filter((t) => !t.done);
  const g = (name: string, f: (t: Task) => boolean) => ({ name, items: open.filter(f) });
  return [
    g("Atrasadas", (t) => !!t.due && t.due < t0),
    g("Hoje", (t) => t.due === t0),
    g("Esta semana", (t) => !!t.due && t.due > t0 && t.due <= t1),
    g("Mais tarde", (t) => !!t.due && t.due > t1),
    g("Sem data", (t) => !t.due),
  ];
}

/** Um dia do baralho: fica de frente ao centro e roda para trás à medida que se afasta. */
function DaySlot({ x, i, step, onCenter, children }: { x: MotionValue<number>; i: number; step: number; onCenter: () => void; children: ReactNode }) {
  const still = useReducedMotion();
  const off = useTransform(x, (v) => Math.max(-3, Math.min(3, i - v / step)));
  const rotateY = useTransform(off, (o) => (still ? 0 : Math.max(-1, Math.min(1, o)) * -32));
  const scale = useTransform(off, (o) => (still ? 1 : 1 - Math.min(Math.abs(o), 2) * 0.07));
  const z = useTransform(off, (o) => (still ? 0 : -Math.min(Math.abs(o), 2) * 70));
  const opacity = useTransform(off, (o) => 1 - Math.min(Math.abs(o), 3) * 0.17);
  return <div className="day-slot" onClick={() => { if (Math.abs(off.get()) > 0.5) onCenter(); }}><motion.div style={{ rotateY, scale, z, opacity, transformPerspective: 1000, height: "100%" }}>{children}</motion.div></div>;
}

function Deck({ days, occ, onEvent, onNew }: { days: Date[]; occ: Occ[]; onEvent: (d: Date, o: Occ) => void; onNew: (d: Date) => void }) {
  const box = useRef<HTMLDivElement>(null);
  const today = iso(new Date());
  const [step, setStep] = useState(320);
  const [center, setCenter] = useState(() => Math.max(0, days.findIndex((d) => iso(d) === today)));
  const { scrollX } = useScroll({ container: box });
  const go = (i: number, smooth = true) => box.current?.scrollTo({ left: i * step, behavior: smooth && !matchMedia("(prefers-reduced-motion: reduce)").matches ? "smooth" : "auto" });
  useLayoutEffect(() => {
    const el = box.current!;
    const measure = () => { const [a, b] = el.querySelectorAll<HTMLElement>(".day-slot"); setStep(b.offsetLeft - a.offsetLeft); };
    const ro = new ResizeObserver(measure); ro.observe(el); measure();
    return () => ro.disconnect();
  }, []);
  useLayoutEffect(() => { go(center, false); }, [step]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => scrollX.on("change", (v) => setCenter(Math.max(0, Math.min(6, Math.round(v / step))))), [scrollX, step]);
  const of = (d: Date) => occ.filter((o) => o.start.startsWith(iso(d)));
  return (
    <>
      <div className="strip" role="group" aria-label="Dias da semana">
        {days.map((d, i) => (
          <button key={i} className={`${i === center ? "on" : ""} ${iso(d) === today ? "today" : ""}`} onClick={() => go(i)} aria-pressed={i === center} aria-label={`${d.toLocaleDateString("pt-PT", { weekday: "long", day: "numeric" })}, ${of(d).length} eventos`}>
            {i === center && <motion.span layoutId="strip-pill" className="strip-pill" transition={spring} />}
            <small>{WD[i]}</small><b>{d.getDate()}</b>
            <span className="dots">{of(d).slice(0, 4).map((o) => <i key={o.event_id + o.start} style={{ background: colorOf(o.kind) }} />)}</span>
          </button>))}
      </div>
      <div className="deck" ref={box}>
        {days.map((d, i) => (
          <DaySlot key={i} x={scrollX} i={i} step={step} onCenter={() => go(i)}>
            <div className={`day ${iso(d) === today ? "today" : ""}`}>
              <div className="day-head"><b>{d.getDate()}</b><span>{d.toLocaleDateString("pt-PT", { weekday: "long" })}</span>
                <button className="round" onClick={() => onNew(d)} aria-label={`Novo evento em ${WD[i]}`}><Icon name="plus" size={18} /></button></div>
              <div className="day-list">
                {of(d).map((o) => (
                  <button key={o.event_id + o.start} className="slot" style={{ "--kind": colorOf(o.kind) } as React.CSSProperties} onClick={() => onEvent(d, o)}>
                    <span>{hhmm(o.start)}–{hhmm(o.end)}</span><strong>{o.title}</strong>
                  </button>))}
                {of(d).length === 0 && <p className="muted small">Dia livre</p>}
              </div>
            </div>
          </DaySlot>))}
      </div>
    </>
  );
}

export default function Agenda() {
  const [monday, setMonday] = useState(() => startOfWeek(new Date()));
  const [occ, setOcc] = useState<Occ[] | null>(() => peek<Occ[]>(eventsUrl(startOfWeek(new Date()))));
  const [tasks, setTasks] = useState<Task[]>(() => peek<Task[]>("/api/agenda/tasks") ?? []);
  const [form, setForm] = useState<{ day: Date; occ: Occ | null } | null>(null);
  const [newTask, setNewTask] = useState("");
  const [newDue, setNewDue] = useState(() => iso(new Date()));
  const [showDone, setShowDone] = useState(false);
  const [editing, setEditing] = useState<Task | null>(null);

  const load = useCallback(async () => {
    const [o, t] = await Promise.all([
      api<Occ[]>(eventsUrl(monday)),
      api<Task[]>("/api/agenda/tasks"),
    ]);
    setOcc(o); setTasks(t);
  }, [monday]);
  useEffect(() => { load().catch((e) => toast(e.message)); }, [load]);

  const groups = groupTasks(tasks, new Date());
  const done = tasks.filter((t) => t.done);
  const days = Array.from({ length: 7 }, (_, i) => addDays(monday, i));
  const todayIso = iso(new Date());
  const label = `${days[0].toLocaleDateString("pt-PT", { day: "numeric", month: "short" })} – ${days[6].toLocaleDateString("pt-PT", { day: "numeric", month: "short" })}`;

  async function subscribeCalendar() {
    try {
      const { path } = await api<{ path: string }>("/api/agenda/feed");
      location.href = `webcal://${location.host}${path}`;  // o iOS abre o Calendário e pergunta se quer subscrever
    } catch (e: any) { toast(e.message); }
  }
  async function addTask(e: React.FormEvent) {
    e.preventDefault();
    if (!newTask.trim()) return;
    await api("/api/agenda/tasks", { body: { title: newTask.trim(), due: newDue || iso(new Date()) } });
    setNewTask(""); load();
  }
  async function toggle(t: Task) {
    setTasks((xs) => xs.map((x) => (x.id === t.id ? { ...x, done: !x.done } : x)));
    try { await api(`/api/agenda/tasks/${t.id}`, { method: "PUT", body: { ...t, done: !t.done } }); }
    catch (e: any) { toast(e.message); load().catch(() => {}); }
  }
  return (
    <>
      <Hero title="Agenda" sub={label}>
        <div className="hero-actions">
          <div className="stepper">
            <button onClick={() => setMonday(addDays(monday, -7))} aria-label="Semana anterior"><Icon name="left" /></button>
            <button onClick={() => setMonday(startOfWeek(new Date()))}>Hoje</button>
            <button onClick={() => setMonday(addDays(monday, 7))} aria-label="Semana seguinte"><Icon name="right" /></button>
          </div>
          <button className="btn primary" onClick={() => setForm({ day: new Date(), occ: null })}><Icon name="plus" size={18} /> Evento</button>
        </div>
      </Hero>
      {occ === null ? <div className="skeleton" style={{ height: 420 }} /> : (
        <motion.div key={iso(monday)} className="bleed" initial={{ opacity: 0, scale: 0.96 }} animate={{ opacity: 1, scale: 1 }} transition={spring}>
          <Deck days={days} occ={occ} onEvent={(d, o) => setForm({ day: d, occ: o })} onNew={(d) => setForm({ day: d, occ: null })} />
        </motion.div>
      )}
      <Reveal><QuickAdd onSaved={load} /></Reveal>
      <Reveal className="card stack">
        <h2>Tarefas</h2>
        <form onSubmit={addTask} className="row" style={{ flexWrap: "wrap" }}><input value={newTask} onChange={(e) => setNewTask(e.target.value)} placeholder="Nova tarefa" aria-label="Nova tarefa" style={{ flex: "1 1 100%" }} /><input type="date" value={newDue} onChange={(e) => setNewDue(e.target.value)} aria-label="Data limite" required style={{ flex: 1, minWidth: 0 }} /><button className="btn" disabled={!newTask.trim() || !newDue}>Adicionar</button></form>
        {tasks.length === 0 && <Empty icon="check" title="Sem tarefas" hint="Escreve acima e escolhe a data limite." />}
        <AnimatePresence initial={false}>
          {groups.filter((g) => g.items.length).map((g) => (
            <div key={g.name} className="stack" style={{ gap: 4 }}>
              <span className="muted small" style={{ fontWeight: 600, letterSpacing: ".04em", textTransform: "uppercase", color: g.name === "Atrasadas" ? "var(--bad)" : undefined }}>{g.name}</span>
              {g.items.map((t) => <TaskRow key={t.id} t={t} onToggle={toggle} onEdit={setEditing} />)}
            </div>
          ))}
        </AnimatePresence>
        {done.length > 0 && (
          <div className="stack" style={{ gap: 4 }}>
            <button className="btn" onClick={() => setShowDone(!showDone)}>{showDone ? "Esconder" : "Mostrar"} concluídas ({done.length})</button>
            {showDone && done.map((t) => <TaskRow key={t.id} t={t} onToggle={toggle} onEdit={setEditing} />)}
          </div>
        )}
      </Reveal>
      <Reveal className="card row between">
        <p className="muted small" style={{ flex: "1 1 200px" }}>Os avisos passam a vir também do Calendário do iPhone, mesmo com o PC desligado.</p>
        <button className="btn" onClick={subscribeCalendar}><Icon name="link" size={16} /> Adicionar ao Calendário</button>
      </Reveal>
      <Reminders />
      {editing && <TaskEditor task={editing} onClose={() => setEditing(null)} onSaved={load} />}
      {form && <EventForm day={form.day} occ={form.occ} onClose={() => setForm(null)} onSaved={load} />}
    </>
  );
}
