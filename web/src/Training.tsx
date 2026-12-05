import { motion } from "motion/react";
import { useCallback, useEffect, useRef, useState } from "react";
import { api, hhmm } from "./api";
import { toast } from "./drafts";
import { Empty, Icon, Spinner, spring } from "./ui";

interface Dash {
  total_workouts: number; weekly: { week: string; sessions: number; sets: number }[]; groups: Record<string, number>;
  days_since: Record<string, number>; alerts: { kind: string; severity: string; title: string; detail: string }[];
  records: { exercise: string; kg: number; reps: number; e1rm: number; date: string }[]; exercises: string[]; last_workout: string | null;
}
interface Plan { sessions: { start: string; end: string; title: string; groups: string[]; exercises: { name: string; sets: number; reps: number; kg: number | null; note: string }[] }[]; warnings: string[] }

function Line({ points }: { points: number[] }) {
  if (points.length < 2) return <p className="muted small">Ainda só há um registo deste exercício.</p>;
  const w = 320, h = 90, min = Math.min(...points), max = Math.max(...points), span = max - min || 1;
  const xy = points.map((p, i) => [(i / (points.length - 1)) * w, h - 8 - ((p - min) / span) * (h - 16)]);
  const d = xy.map((p, i) => `${i ? "L" : "M"}${p[0].toFixed(1)},${p[1].toFixed(1)}`).join(" ");
  return (
    <svg viewBox={`0 0 ${w} ${h}`} width="100%" role="img" aria-label="Evolução da força estimada">
      <motion.path d={d} fill="none" stroke="var(--accent)" strokeWidth="2.5" strokeLinecap="round" initial={{ pathLength: 0 }} animate={{ pathLength: 1 }} transition={{ duration: 0.9, ease: "easeOut" }} />
      {xy.map((p, i) => <circle key={i} cx={p[0]} cy={p[1]} r="3" fill="var(--accent)" />)}
    </svg>
  );
}

export default function Training() {
  const [d, setD] = useState<Dash | null>(null);
  const [ex, setEx] = useState("");
  const [prog, setProg] = useState<any>(null);
  const [plan, setPlan] = useState<Plan | null>(null);
  const [coach, setCoach] = useState("");
  const [busy, setBusy] = useState("");
  const [target, setTarget] = useState(3);
  const file = useRef<HTMLInputElement>(null);

  const load = useCallback(async () => {
    const [dash, prefs] = await Promise.all([api<Dash>("/api/training/dashboard"), api("/api/training/prefs")]);
    setD(dash); setTarget(prefs.sessions_target);
    setEx((cur) => cur || dash.records[0]?.exercise || dash.exercises[0] || "");
  }, []);
  useEffect(() => { load().catch((e) => toast(e.message)); }, [load]);
  useEffect(() => { if (ex) api(`/api/training/exercise?name=${encodeURIComponent(ex)}`).then(setProg).catch(() => {}); }, [ex]);

  async function importCsv(f: File) {
    setBusy("import");
    const form = new FormData(); form.append("file", f);
    try {
      const r = await api("/api/training/import", { form });
      toast(r.new ? `${r.new} treinos novos importados` : "Nada de novo neste ficheiro");
      await load();
    } catch (e: any) { toast(e.message); } finally { setBusy(""); }
  }
  async function makePlan() {
    setBusy("plan");
    try { await api("/api/training/prefs", { method: "PUT", body: { sessions_target: target } }); setPlan(await api("/api/training/plan", { body: {} })); }
    catch (e: any) { toast(e.message); } finally { setBusy(""); }
  }
  async function applyPlan() {
    const r = await api("/api/training/plan/apply", { body: plan });
    toast(`${r.created} treinos adicionados à agenda`); setPlan(null);
  }
  async function askCoach() {
    setBusy("coach");
    try { setCoach((await api("/api/training/coach", { body: {} })).text); } catch (e: any) { toast(e.message); } finally { setBusy(""); }
  }

  if (!d) return <div className="page"><div className="skeleton" style={{ height: 200 }} /></div>;
  const importer = (
    <>
      <input ref={file} type="file" accept=".csv,text/csv" hidden onChange={(e) => e.target.files?.[0] && importCsv(e.target.files[0])} />
      <button className="btn" onClick={() => file.current?.click()} disabled={busy === "import"}>{busy === "import" ? <Spinner /> : <Icon name="upload" size={16} />} Importar CSV da Hevy</button>
    </>
  );
  if (d.total_workouts === 0) return (
    <div className="page"><h1>Treino</h1>
      <Empty icon="training" title="Importa os teus treinos" hint="Na Hevy: Perfil → Definições → Exportar dados. Escolhe o ficheiro workouts.csv aqui. Os dados ficam cifrados neste computador.">{importer}</Empty></div>
  );
  const maxSessions = Math.max(1, ...d.weekly.map((w) => w.sessions));
  const maxSets = Math.max(1, ...Object.values(d.groups));
  const history: number[] = (prog?.history ?? []).map((h: any) => h.e1rm).filter((x: number | null) => x != null);
  return (
    <div className="page">
      <div className="page-head"><div><h1>Treino</h1><p className="muted">{d.total_workouts} treinos · último a {d.last_workout?.slice(0, 10)}</p></div>{importer}</div>

      {d.alerts.length > 0 && <div className="card stack"><h3>Atenção</h3>
        {d.alerts.map((a, i) => <motion.div key={a.title} className={`alert ${a.severity}`} initial={{ opacity: 0, x: -8 }} animate={{ opacity: 1, x: 0 }} transition={{ ...spring, delay: i * 0.05 }}><div><strong>{a.title}</strong><div className="muted small">{a.detail}</div></div></motion.div>)}
      </div>}

      <div className="grid">
        <div className="card stack"><h3>Treinos por semana</h3>
          <div className="bars">{d.weekly.map((w, i) => <div key={w.week}><motion.span initial={{ scaleY: 0 }} animate={{ scaleY: 1 }} transition={{ ...spring, delay: i * 0.03 }} style={{ height: `${(w.sessions / maxSessions) * 100}%`, opacity: w.sessions ? 1 : 0.25 }} title={`${w.sessions} treinos`} />{i % 3 === 0 ? w.week.slice(8) + "/" + w.week.slice(5, 7) : ""}</div>)}</div></div>
        <div className="card stack"><h3>Séries por grupo (4 semanas)</h3>
          {Object.entries(d.groups).sort((a, b) => b[1] - a[1]).map(([g, n]) => <div className="hbar" key={g}><span>{g}</span><motion.i initial={{ scaleX: 0 }} animate={{ scaleX: 1 }} transition={spring} style={{ width: `${(n / maxSets) * 100}%` }} /><b>{n}</b></div>)}
          {Object.keys(d.groups).length === 0 && <p className="muted">Sem treinos nas últimas 4 semanas.</p>}</div>
      </div>

      <div className="card stack">
        <div className="row between"><h3>Progressão</h3><select value={ex} onChange={(e) => setEx(e.target.value)} style={{ maxWidth: 280 }} aria-label="Exercício">{d.exercises.map((x) => <option key={x}>{x}</option>)}</select></div>
        <Line points={history} />
        {prog?.next && <p>Próximo treino: <strong>{prog.next.kg != null ? `${prog.next.kg} kg × ${prog.next.reps}` : `${prog.next.reps} repetições`}</strong> <span className="muted">— {prog.next.note}</span></p>}
      </div>

      <div className="card stack">
        <div className="row between"><h3>Plano da semana</h3>
          <div className="row"><select value={target} onChange={(e) => setTarget(Number(e.target.value))} aria-label="Treinos por semana" style={{ width: 120 }}>{[2, 3, 4, 5].map((n) => <option key={n} value={n}>{n} treinos</option>)}</select>
            <button className="btn primary" onClick={makePlan} disabled={busy === "plan"}>{busy === "plan" ? <Spinner /> : <Icon name="bolt" size={16} />} Gerar</button></div></div>
        <p className="muted small">Usa os teus tempos livres da agenda e os grupos há mais tempo parados.</p>
        {plan?.warnings.map((w) => <p key={w} className="error">{w}</p>)}
        {plan?.sessions.map((s, i) => (
          <motion.div className="alert baixa plan-session" key={s.start} initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} transition={{ ...spring, delay: i * 0.07 }} style={{ flexDirection: "column" }}>
            <strong>{new Date(s.start).toLocaleDateString("pt-PT", { weekday: "long", day: "numeric", month: "short" })} · {hhmm(s.start)}–{hhmm(s.end)} · {s.title}</strong>
            {s.exercises.map((e) => <span className="small muted" key={e.name}>{e.name}: {e.sets}×{e.reps}{e.kg ? ` @ ${e.kg} kg` : ""}</span>)}
          </motion.div>))}
        {plan && plan.sessions.length > 0 && <button className="btn primary" onClick={applyPlan}><Icon name="agenda" size={16} /> Adicionar à agenda</button>}
      </div>

      <div className="grid">
        <div className="card stack"><h3>Recordes (força estimada)</h3>
          {d.records.slice(0, 6).map((r) => <div className="row between small" key={r.exercise}><span>{r.exercise}</span><b>{r.kg} kg × {r.reps}</b></div>)}</div>
        <div className="card stack"><div className="row between"><h3>Treinador</h3><button className="btn" onClick={askCoach} disabled={busy === "coach"}>{busy === "coach" ? <Spinner /> : "Pedir conselho"}</button></div>
          {coach ? <p style={{ whiteSpace: "pre-wrap" }}>{coach}</p> : <p className="muted small">Comenta os teus números da última semana. Só envia contagens e tipos de exercício, nunca notas.</p>}</div>
      </div>
    </div>
  );
}
