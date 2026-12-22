import { motion } from "motion/react";
import { useCallback, useEffect, useRef, useState } from "react";
import { WD, api, hhmm, peek } from "../api";
import { toast } from "./drafts";
import { Empty, Icon, Spinner, spring } from "./ui";

interface Dash {
  total_workouts: number; weekly: { week: string; sessions: number; sets: number }[]; groups: Record<string, number>;
  days_since: Record<string, number>; alerts: { kind: string; severity: string; title: string; detail: string }[];
  records: { exercise: string; kg: number; reps: number; e1rm: number; date: string }[]; exercises: string[]; last_workout: string | null;
}
interface Plan { sessions: { start: string; end: string; title: string; groups: string[]; exercises: { name: string; sets: number; reps: number; kg: number | null; note: string }[] }[]; warnings: string[] }

interface Row { date: string; kg: number | null; reps: number | null; e1rm: number | null; volume: number; sets: { kg: number | null; reps: number | null }[] }

/** Evolução do exercício: passa o rato (ou toca) numa bolinha para ver a carga e as séries desse treino. */
function Progress({ rows }: { rows: Row[] }) {
  const [active, setActive] = useState<number | null>(null);
  const [W, setW] = useState(240);
  const box = useRef<HTMLDivElement>(null);
  useEffect(() => {  // o gráfico usa a largura real: o texto mantém o tamanho em ecrãs pequenos
    const el = box.current;
    if (!el) return;
    const ro = new ResizeObserver(() => setW(Math.max(240, Math.round(el.clientWidth))));
    ro.observe(el); setW(Math.max(240, Math.round(el.clientWidth)));
    return () => ro.disconnect();
  }, []);
  const useE1rm = rows.some((r) => r.e1rm != null);
  const val = (r: Row) => (useE1rm ? r.e1rm : r.kg ?? r.reps) ?? 0;
  const H = 200, L = 40, R = 14, T = 22, B = 28;
  const vals = rows.map(val);
  let min = Math.min(...vals), max = Math.max(...vals);
  if (max === min) { min -= 1; max += 1; }
  const pad = (max - min) * 0.12; min -= pad; max += pad;
  const x = (i: number) => (rows.length === 1 ? (L + W - R) / 2 : L + (i / (rows.length - 1)) * (W - L - R));
  const y = (v: number) => T + (1 - (v - min) / (max - min)) * (H - T - B);
  const pts = rows.map((r, i) => [x(i), y(val(r))] as const);
  const d = pts.map((p, i) => `${i ? "L" : "M"}${p[0].toFixed(1)},${p[1].toFixed(1)}`).join(" ");
  const fmtDate = (iso: string, long = false) => new Date(iso + "T12:00").toLocaleDateString("pt-PT", long ? { weekday: "short", day: "numeric", month: "short", year: "numeric" } : { day: "numeric", month: "short" });
  const fmt = (n: number) => (Math.round(n * 10) / 10).toString().replace(".", ",");
  const unit = useE1rm ? "kg" : rows.some((r) => r.kg != null) ? "kg" : "reps";
  const act = active != null ? rows[active] : null;
  return (
    <div ref={box} style={{ position: "relative", minWidth: 0, width: "100%" }} onMouseLeave={() => setActive(null)}>
      {rows.length === 0 ? <p className="muted small">Sem registos deste exercício.</p> : <>
      <svg width={W} height={H} style={{ display: "block", overflow: "visible", maxWidth: "100%" }} role="group" aria-label="Evolução do exercício">
        {[0, 0.5, 1].map((t) => { const v = min + pad + t * (max - min - 2 * pad); return (
          <g key={t}><line x1={L} x2={W - R} y1={y(v)} y2={y(v)} stroke="var(--line)" strokeDasharray="3 5" />
            <text x={L - 8} y={y(v) + 4} textAnchor="end" fontSize="11" fill="var(--muted)">{fmt(v)}</text></g>); })}
        <text x={L} y={H - 8} fontSize="11" fill="var(--muted)">{fmtDate(rows[0].date)}</text>
        {rows.length > 1 && <text x={W - R} y={H - 8} textAnchor="end" fontSize="11" fill="var(--muted)">{fmtDate(rows[rows.length - 1].date)}</text>}
        <text x={L} y={11} fontSize="10.5" fill="var(--muted)">{useE1rm ? "força estimada (kg)" : unit}</text>
        <motion.path d={d} fill="none" stroke="var(--accent)" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round" initial={{ pathLength: 0 }} animate={{ pathLength: 1 }} transition={{ duration: 0.9, ease: "easeOut" }} />
        {pts.map((p, i) => (
          <g key={i} tabIndex={0} role="img" aria-label={`${fmtDate(rows[i].date, true)}: ${rows[i].sets.length} séries`} style={{ cursor: "pointer", outline: "none" }}
            onMouseEnter={() => setActive(i)} onFocus={() => setActive(i)} onBlur={() => setActive(null)} onClick={() => setActive(i)}>
            <circle cx={p[0]} cy={p[1]} r="16" fill="transparent" />
            <circle cx={p[0]} cy={p[1]} r={active === i ? 7 : 4.5} fill="var(--accent)" stroke="var(--surface)" strokeWidth="2" style={{ transition: "r .12s" }} />
          </g>
        ))}
      </svg>
      {act && active != null && (
        <div role="tooltip" style={{ position: "absolute", left: pts[active][0], top: pts[active][1], transform: `translate(${pts[active][0] < W * 0.35 ? "-15%" : pts[active][0] > W * 0.65 ? "-85%" : "-50%"}, calc(-100% - 14px))`,
          background: "var(--surface-2)", border: "1px solid var(--line)", borderRadius: 12, padding: "9px 12px", fontSize: 12.5, lineHeight: 1.45, pointerEvents: "none", boxShadow: "0 8px 24px rgba(0,0,0,.35)", zIndex: 5, whiteSpace: "nowrap" }}>
          <strong style={{ display: "block", marginBottom: 3 }}>{fmtDate(act.date, true)}</strong>
          <span className="muted">{act.sets.length} {act.sets.length === 1 ? "série" : "séries"}</span>
          {act.sets.map((s, i) => <div key={i}>{i + 1}. {s.kg != null ? `${fmt(s.kg)} kg` : "peso corporal"} × {s.reps ?? "–"}</div>)}
          {act.e1rm != null && <div className="muted" style={{ marginTop: 3 }}>força estimada {fmt(act.e1rm)} kg</div>}
        </div>
      )}
      </>}
    </div>
  );
}

/** Estado de recuperação de cada grupo muscular, por dias desde o último treino. */
const state = (days: number) => days <= 2 ? { label: "a recuperar", color: "var(--muted)" } : days <= 7 ? { label: "em dia", color: "var(--good)" } : days <= 14 ? { label: "atenção", color: "var(--warn)" } : { label: "em falta", color: "var(--bad)" };

function Status({ d }: { d: Dash }) {
  const rows = Object.entries(d.days_since).sort((a, b) => b[1] - a[1]);
  const ok = rows.filter(([, n]) => n <= 7).length;
  return (
    <div className="card stack">
      <div className="row between"><h3>Estado</h3><span className="mono muted">{d.alerts.length} prioridade{d.alerts.length === 1 ? "" : "s"} · {ok}/{rows.length} grupos em dia</span></div>
      {d.alerts.length === 0 ? <p className="muted">Sem alertas. Estás a treinar todos os grupos com regularidade.</p> : d.alerts.map((a, i) => (
        <motion.div key={a.title} className="prio" initial={{ opacity: 0, x: -8 }} animate={{ opacity: 1, x: 0 }} transition={{ ...spring, delay: i * 0.05 }}>
          <span className={`tag ${a.severity}`}>{a.severity}</span>
          <div><strong style={{ fontWeight: 550 }}>{a.title}</strong><div className="muted small">{a.detail}</div></div>
        </motion.div>
      ))}
      <div style={{ marginTop: 6 }}>
        {rows.map(([g, n], i) => { const s = state(n); return (
          <div className="gauge" key={g}>
            <span>{g}</span>
            <span className="track"><motion.span className="fill" style={{ width: `${Math.min(n / 21, 1) * 100}%`, background: s.color }} initial={{ scaleX: 0 }} animate={{ scaleX: 1 }} transition={{ ...spring, delay: 0.05 * i }} /></span>
            <span className="d" title={s.label}>{n} d · {s.label}</span>
          </div>); })}
      </div>
    </div>
  );
}

export default function Training() {
  const [d, setD] = useState<Dash | null>(() => peek<Dash>("/api/training/dashboard"));
  const [ex, setEx] = useState("");
  const [prog, setProg] = useState<any>(null);
  const [plan, setPlan] = useState<Plan | null>(null);
  const [coach, setCoach] = useState("");
  const [busy, setBusy] = useState("");
  const [target, setTarget] = useState(3);
  const [days, setDays] = useState<number[]>([0, 1, 2, 3, 4, 5, 6]);
  const file = useRef<HTMLInputElement>(null);

  const load = useCallback(async () => {
    const [dash, prefs] = await Promise.all([api<Dash>("/api/training/dashboard"), api("/api/training/prefs")]);
    setD(dash); setTarget(prefs.sessions_target); setDays(prefs.training_days);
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
  const toggleDay = (i: number) => {
    const next = days.includes(i) ? days.filter((x) => x !== i) : [...days, i].sort();
    setDays(next);
    api("/api/training/prefs", { method: "PUT", body: { training_days: next } }).catch(() => {});
  };
  async function makePlan() {
    setBusy("plan");
    try {
      await api("/api/training/prefs", { method: "PUT", body: { sessions_target: target, training_days: days } });
      setPlan(await api("/api/training/plan", { body: { days } }));
    } catch (e: any) { toast(e.message); } finally { setBusy(""); }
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
  return (
    <div className="page">
      <div className="page-head"><div><h1>Treino</h1><p className="muted">{d.total_workouts} treinos · último a {d.last_workout?.slice(0, 10)}</p></div>{importer}</div>

      <Status d={d} />

      <div className="card stack"><h3>Treinos por semana</h3>
        <div className="bars">{d.weekly.map((w, i) => <div key={w.week}><motion.span initial={{ scaleY: 0 }} animate={{ scaleY: 1 }} transition={{ ...spring, delay: i * 0.03 }} style={{ height: `${(w.sessions / maxSessions) * 100}%`, opacity: w.sessions ? 1 : 0.25 }} title={`${w.sessions} treinos`} />{i % 3 === 0 ? w.week.slice(8) + "/" + w.week.slice(5, 7) : ""}</div>)}</div></div>

      <div className="card stack"><h3>Séries por grupo (4 semanas)</h3>
        {Object.entries(d.groups).sort((a, b) => b[1] - a[1]).map(([g, n]) => <div className="hbar" key={g}><span>{g}</span><motion.i initial={{ scaleX: 0 }} animate={{ scaleX: 1 }} transition={spring} style={{ width: `${(n / maxSets) * 100}%` }} /><b>{n}</b></div>)}
        {Object.keys(d.groups).length === 0 && <p className="muted">Sem treinos nas últimas 4 semanas.</p>}</div>

      <div className="card stack">
        <div className="row between"><h3>Progressão</h3><select value={ex} onChange={(e) => setEx(e.target.value)} style={{ maxWidth: 260 }} aria-label="Exercício">{d.exercises.map((x) => <option key={x}>{x}</option>)}</select></div>
        <Progress rows={prog?.history ?? []} />
        {prog?.next && <p>Próximo treino: <strong>{prog.next.kg != null ? `${prog.next.kg} kg × ${prog.next.reps}` : `${prog.next.reps} repetições`}</strong> <span className="muted">— {prog.next.note}</span></p>}
      </div>

      <div className="card stack">
        <h3>Plano da semana</h3>
        <p className="muted small">Diz quantos treinos queres e em que dias podes treinar. Só uso dias em que também tenhas tempo livre na agenda.</p>
        <div className="row between" style={{ alignItems: "flex-start", flexWrap: "wrap" }}>
          <div className="stack" style={{ gap: 6 }}><span className="muted small">Dias disponíveis</span>
            <div className="toggle-group" role="group" aria-label="Dias disponíveis">{WD.map((n, i) => <button key={n} className={`toggle ${days.includes(i) ? "on" : ""}`} aria-pressed={days.includes(i)} onClick={() => toggleDay(i)}>{n}</button>)}</div></div>
          <div className="stack" style={{ gap: 6 }}><span className="muted small">Treinos</span>
            <select value={target} onChange={(e) => setTarget(Number(e.target.value))} aria-label="Treinos por semana" style={{ width: 120 }}>{[1, 2, 3, 4, 5, 6].map((n) => <option key={n} value={n}>{n} treino{n > 1 ? "s" : ""}</option>)}</select></div>
        </div>
        {days.length > 0 && days.length < target && <p className="warn">Escolheste {target} treinos mas só {days.length} dia{days.length > 1 ? "s" : ""}. Vou fazer no máximo {days.length}.</p>}
        <div><button className="btn primary" onClick={makePlan} disabled={busy === "plan" || days.length === 0}>{busy === "plan" ? <Spinner /> : <Icon name="bolt" size={16} />} Gerar plano</button></div>
        {plan?.warnings.map((w) => <p key={w} className="warn">{w}</p>)}
        {plan?.sessions.map((s, i) => (
          <motion.div className="plan-session" key={s.start} initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} transition={{ ...spring, delay: i * 0.07 }}>
            <strong style={{ fontWeight: 600 }}>{new Date(s.start).toLocaleDateString("pt-PT", { weekday: "long", day: "numeric", month: "short" })} <span className="mono muted">{hhmm(s.start)}–{hhmm(s.end)}</span> · {s.title}</strong>
            {s.exercises.map((e) => <span className="small muted" key={e.name}>{e.name}: {e.sets}×{e.reps}{e.kg ? ` @ ${e.kg} kg` : ""}</span>)}
          </motion.div>))}
        {plan && plan.sessions.length > 0 && <div><button className="btn primary" onClick={applyPlan}><Icon name="agenda" size={16} /> Adicionar à agenda</button></div>}
      </div>

      <div className="card stack"><h3>Recordes (força estimada)</h3>
        <div className="list">{d.records.slice(0, 6).map((r) => <div className="li" key={r.exercise}><span className="grow">{r.exercise}</span><span className="end">{r.kg} kg × {r.reps}</span></div>)}</div></div>

      <div className="card stack"><div className="row between"><h3>Treinador</h3><button className="btn" onClick={askCoach} disabled={busy === "coach"}>{busy === "coach" ? <Spinner /> : "Pedir conselho"}</button></div>
        {coach ? <p style={{ whiteSpace: "pre-wrap" }}>{coach}</p> : <p className="muted small">Comenta os teus números da última semana. Só envia contagens e tipos de exercício, nunca notas.</p>}</div>
    </div>
  );
}
