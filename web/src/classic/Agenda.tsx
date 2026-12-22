import { AnimatePresence, motion } from "motion/react";
import { useCallback, useEffect, useState } from "react";
import { type Draft, type Occ, type Task, WD, addDays, api, eventsUrl, hhmm, iso, isoTime, peek, startOfWeek } from "../api";
import { QuickAdd, colorOf, toast } from "./drafts";
import Reminders from "./Reminders";
import { Empty, Icon, Sheet, Spinner, spring } from "./ui";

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
    <div className="page">
      <div className="page-head">
        <div><h1>Agenda</h1><p className="muted">{label}</p></div>
        <div className="row">
          <button className="icon-btn" onClick={() => setMonday(addDays(monday, -7))} aria-label="Semana anterior"><Icon name="left" /></button>
          <button className="btn" onClick={() => setMonday(startOfWeek(new Date()))}>Hoje</button>
          <button className="icon-btn" onClick={() => setMonday(addDays(monday, 7))} aria-label="Semana seguinte"><Icon name="right" /></button>
          <button className="btn primary" onClick={() => setForm({ day: new Date(), occ: null })}><Icon name="plus" size={18} /> Evento</button>
        </div>
      </div>
      <QuickAdd onSaved={load} />
      {occ === null ? <div className="skeleton" style={{ height: 260 }} /> : (
        <AnimatePresence mode="wait">
          <motion.div key={iso(monday)} className="week" initial={{ opacity: 0, x: 16 }} animate={{ opacity: 1, x: 0 }} exit={{ opacity: 0 }} transition={{ duration: 0.18 }}>
            {days.map((d, i) => {
              const list = occ.filter((o) => o.start.startsWith(iso(d)));
              return (
                <div key={i} className={`day ${iso(d) === todayIso ? "today" : ""}`}>
                  <div className="day-head"><span>{WD[i]}</span><b>{d.getDate()}</b></div>
                  {list.map((o) => (
                    <button key={o.event_id + o.start} className="pill" style={{ borderColor: colorOf(o.kind), textAlign: "left" }} onClick={() => setForm({ day: d, occ: o })}>
                      <b>{hhmm(o.start)}</b> {o.title}
                    </button>
                  ))}
                  <button className="icon-btn" style={{ marginTop: "auto", width: 28, height: 28 }} onClick={() => setForm({ day: d, occ: null })} aria-label={`Novo evento em ${WD[i]}`}><Icon name="plus" size={14} /></button>
                </div>
              );
            })}
          </motion.div>
        </AnimatePresence>
      )}
      <div className="card stack">
        <h3>Tarefas</h3>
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
      </div>
      <div className="card row between" style={{ gap: 12, flexWrap: "wrap" }}>
        <p className="muted small" style={{ flex: "1 1 200px" }}>Os avisos passam a vir também do Calendário do iPhone, mesmo com o PC desligado.</p>
        <button className="btn" onClick={subscribeCalendar}><Icon name="link" size={16} /> Adicionar ao Calendário</button>
      </div>
      <Reminders />
      {editing && <TaskEditor task={editing} onClose={() => setEditing(null)} onSaved={load} />}
      {form && <EventForm day={form.day} occ={form.occ} onClose={() => setForm(null)} onSaved={load} />}
    </div>
  );
}
