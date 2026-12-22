import { motion } from "motion/react";
import { lazy, useCallback, useEffect, useMemo, useRef, useState } from "react";
import { WD, api, hhmm, peek } from "../api";
import { toast } from "./drafts";
import Scene from "./Scene";
import { Empty, Hero, Icon, Reveal, Spinner, Tilt, spring, useThrough } from "./ui";

const Weeks = lazy(() => import("./three/Weeks"));
const Muscles = lazy(() => import("./three/Muscles"));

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
  const H = 260, L = 40, R = 14, T = 22, B = 28;
  const vals = rows.map(val);
  let min = Math.min(...vals), max = Math.max(...vals);
  if (max === min) { min -= 1; max += 1; }
  const pad = (max - min) * 0.12; min -= pad; max += pad;
  const x = (i: number) => (rows.length === 1 ? (L + W - R) / 2 : L + (i / (rows.length - 1)) * (W - L - R));
  const y = (v: number) => T + (1 - (v - min) / (max - min)) * (H - T - B);
  const pts = rows.map((r, i) => [x(i), y(val(r))] as const);
  const d = pts.map((p, i) => `${i ? "L" : "M"}${p[0].toFixed(1)},${p[1].toFixed(1)}`).join(" ");
  const area = `${d} L${pts[pts.length - 1]?.[0]},${H - B} L${pts[0]?.[0]},${H - B} Z`;
  const scrub = (e: React.PointerEvent) => { const px = e.clientX - e.currentTarget.getBoundingClientRect().left; let best = 0; pts.forEach((p, i) => { if (Math.abs(p[0] - px) < Math.abs(pts[best][0] - px)) best = i; }); setActive(best); };
  const fmtDate = (iso: string, long = false) => new Date(iso + "T12:00").toLocaleDateString("pt-PT", long ? { weekday: "short", day: "numeric", month: "short", year: "numeric" } : { day: "numeric", month: "short" });
  const fmt = (n: number) => (Math.round(n * 10) / 10).toString().replace(".", ",");
  const unit = useE1rm ? "kg" : rows.some((r) => r.kg != null) ? "kg" : "reps";
  const act = active != null ? rows[active] ?? null : null;
  return (
    <div ref={box} style={{ position: "relative", minWidth: 0, width: "100%" }} onMouseLeave={() => setActive(null)}>
      {rows.length === 0 ? <p className="muted small">Sem registos deste exercício.</p> : <>
      <svg width={W} height={H} style={{ display: "block", overflow: "visible", maxWidth: "100%", touchAction: "pan-y" }} onPointerMove={scrub} onPointerDown={scrub} role="group" aria-label="Evolução do exercício">
        {[0, 0.5, 1].map((t) => { const v = min + pad + t * (max - min - 2 * pad); return (
          <g key={t}><line x1={L} x2={W - R} y1={y(v)} y2={y(v)} stroke="var(--line)" strokeDasharray="3 5" />
            <text x={L - 8} y={y(v) + 4} textAnchor="end" fontSize="11" fill="var(--muted)">{fmt(v)}</text></g>); })}
        <text x={L} y={H - 8} fontSize="11" fill="var(--muted)">{fmtDate(rows[0].date)}</text>
        {rows.length > 1 && <text x={W - R} y={H - 8} textAnchor="end" fontSize="11" fill="var(--muted)">{fmtDate(rows[rows.length - 1].date)}</text>}
        <text x={L} y={11} fontSize="10.5" fill="var(--muted)">{useE1rm ? "força estimada (kg)" : unit}</text>
        <defs><linearGradient id="fill" x1="0" x2="0" y1="0" y2="1"><stop offset="0" stopColor="var(--accent)" stopOpacity=".28" /><stop offset="1" stopColor="var(--accent)" stopOpacity="0" /></linearGradient></defs>
        <motion.path key={"a" + d} d={area} fill="url(#fill)" initial={{ opacity: 0 }} animate={{ opacity: 1 }} transition={{ duration: 0.8, delay: 0.4 }} />
        {active != null && pts[active] && <line x1={pts[active][0]} x2={pts[active][0]} y1={T} y2={H - B} stroke="var(--muted)" strokeOpacity=".5" />}
        <motion.path key={d} d={d} fill="none" stroke="var(--accent)" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round" initial={{ pathLength: 0 }} animate={{ pathLength: 1 }} transition={{ duration: 0.9, ease: "easeOut" }} />
        {pts.map((p, i) => (
          <g key={i} tabIndex={0} role="img" aria-label={`${fmtDate(rows[i].date, true)}: ${rows[i].sets.length} séries`} style={{ cursor: "pointer", outline: "none" }}
            onFocus={() => setActive(i)} onBlur={() => setActive(null)} onClick={() => setActive(i)}>
            <circle cx={p[0]} cy={p[1]} r="16" fill="transparent" />
            <circle cx={p[0]} cy={p[1]} r={active === i ? 7 : rows.length > 24 ? 0 : 4} fill="var(--accent)" stroke="var(--surface)" strokeWidth="2" style={{ transition: "r .12s" }} />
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

const STATE_HEX: Record<string, string> = { "a recuperar": "#8a93a8", "em dia": "#2fbf71", "atenção": "#f2a93b", "em falta": "#ef5350" };

/** Corpo em 3D: altura = séries em 4 semanas, cor = há quantos dias não treinas o grupo. A lista ao lado diz o mesmo por escrito. */
function Body({ d }: { d: Dash }) {
  const box = useRef<HTMLDivElement>(null), labels = useRef<(HTMLElement | null)[]>([]);
  const scroll = useThrough(box);
  const [active, setActive] = useState<string | null>(null);
  const rows = useMemo(() => [...new Set([...Object.keys(d.days_since), ...Object.keys(d.groups)])].map((name) => {
    const days = d.days_since[name] ?? 99, s = state(days);
    return { name, days, sets: d.groups[name] ?? 0, label: s.label, color: STATE_HEX[s.label] };
  }).sort((a, b) => b.sets - a.sets), [d]);
  const ok = rows.filter((r) => r.days <= 7).length;
  return (
    <div className="body-map" ref={box}>
      <div className="body-text">
        <h2>Equilíbrio muscular</h2>
        <p className="muted">{ok} de {rows.length} grupos em dia. A altura mostra as séries das últimas 4 semanas; a cor, há quanto tempo não treinas.</p>
        <div className="legend">{Object.entries(STATE_HEX).map(([k, c]) => <span key={k}><i style={{ background: c }} />{k}</span>)}</div>
        <div className="muscles">{rows.map((r) => (
          <button key={r.name} className={active === r.name ? "on" : ""} aria-pressed={active === r.name} onMouseEnter={() => setActive(r.name)} onFocus={() => setActive(r.name)} onClick={() => setActive(r.name)}>
            <i style={{ background: r.color }} /><span className="grow">{r.name}</span><b>{r.sets}</b><small>séries</small><span className="d">{r.days} d · {r.label}</span></button>))}</div>
      </div>
      <Scene className="body-scene" label="Séries por grupo muscular em 3D" overlay={rows.map((r, i) => <span key={r.name} className={`tag3d ${active === r.name ? "on" : ""}`} ref={(el) => { labels.current[i] = el; }}>{r.name}</span>)}>
        {(live) => <Muscles live={live} items={rows} active={active} onPick={setActive} labels={labels} scroll={scroll} />}
      </Scene>
    </div>
  );
}

/** Últimas 12 semanas em colunas 3D. Passa o rato, toca ou usa as setas para ver cada semana. */
function WeeksChart({ weekly }: { weekly: Dash["weekly"] }) {
  const box = useRef<HTMLDivElement>(null), labels = useRef<(HTMLElement | null)[]>([]);
  const scroll = useThrough(box);
  const [by, setBy] = useState<"sessions" | "sets">("sessions");
  const [i, setI] = useState(() => Math.max(0, weekly.findLastIndex((x) => x.sessions > 0)));
  const w = weekly[i], values = useMemo(() => weekly.map((x) => x[by]), [weekly, by]);
  const max = Math.max(1, ...values);
  const day = (s: string) => new Date(s + "T12:00").toLocaleDateString("pt-PT", { day: "numeric", month: "short" });
  if (!w) return null;
  return (
    <div ref={box} className="weeks">
      <div className="card-head">
        <div><h2>{i === weekly.length - 1 ? "Esta semana" : `Semana de ${day(w.week)}`}</h2>
          <p className="readout" aria-live="polite"><b>{w.sessions}</b> {w.sessions === 1 ? "treino" : "treinos"}<b>{w.sets}</b> séries</p></div>
        <div className="seg" role="group" aria-label="Medida">{([["sessions", "Treinos"], ["sets", "Séries"]] as const).map(([k, l]) => (
          <button key={k} className={by === k ? "on" : ""} aria-pressed={by === k} onClick={() => setBy(k)}>{by === k && <motion.span layoutId="seg" className="thumb" transition={spring} />}<span>{l}</span></button>))}</div>
      </div>
      <Scene className="weeks-scene" label={`Treinos das últimas ${weekly.length} semanas em 3D`}
        fallback={<div className="bars">{values.map((v, k) => <button key={k} onClick={() => setI(k)} aria-label={`Semana de ${day(weekly[k].week)}`}><span style={{ height: `${(v / max) * 100}%` }} className={k === i ? "on" : ""} /></button>)}</div>}
        overlay={weekly.map((x, k) => k % 3 === 0 && <span key={x.week} className="tag3d" ref={(el) => { labels.current[k] = el; }}>{day(x.week)}</span>)}>
        {(live) => <Weeks live={live} values={values} active={i} onPick={setI} labels={labels} scroll={scroll} />}
      </Scene>
      <input className="scrubber" type="range" min={0} max={weekly.length - 1} value={i} onChange={(e) => setI(Number(e.target.value))} aria-label="Semana" aria-valuetext={`Semana de ${day(w.week)}: ${w.sessions} treinos, ${w.sets} séries`} />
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

  if (!d) return <><div className="skeleton" style={{ height: 160 }} /><div className="skeleton" style={{ height: 420 }} /></>;
  const importer = (
    <>
      <input ref={file} type="file" accept=".csv,text/csv" hidden onChange={(e) => e.target.files?.[0] && importCsv(e.target.files[0])} />
      <button className="btn" onClick={() => file.current?.click()} disabled={busy === "import"}>{busy === "import" ? <Spinner /> : <Icon name="upload" size={16} />} Importar CSV da Hevy</button>
    </>
  );
  if (d.total_workouts === 0) return (
    <><Hero title="Treino" />
      <Empty icon="training" title="Importa os teus treinos" hint="Na Hevy: Perfil → Definições → Exportar dados. Escolhe o ficheiro workouts.csv aqui. Os dados ficam cifrados neste computador.">{importer}</Empty></>
  );
  return (
    <>
      <Hero title="Treino" sub={`${d.total_workouts} treinos. Último a ${d.last_workout ? new Date(d.last_workout).toLocaleDateString("pt-PT", { day: "numeric", month: "long" }) : "–"}.`}><div className="hero-actions">{importer}</div></Hero>
      <Reveal><WeeksChart weekly={d.weekly} /></Reveal>
      <Reveal className="card"><h2>Prioridades</h2>
        {d.alerts.length === 0 ? <p className="muted">Sem alertas. Estás a treinar todos os grupos com regularidade.</p> : d.alerts.map((a) => (
          <div key={a.title} className="prio"><span className={`tag ${a.severity}`}>{a.severity}</span><div><strong>{a.title}</strong><div className="muted small">{a.detail}</div></div></div>))}</Reveal>
      <Reveal><Body d={d} /></Reveal>

      <Reveal className="card stack">
        <div className="card-head"><h2>Progressão</h2><select value={ex} onChange={(e) => setEx(e.target.value)} style={{ maxWidth: 260 }} aria-label="Exercício">{d.exercises.map((x) => <option key={x}>{x}</option>)}</select></div>
        <Progress rows={prog?.history ?? []} />
        {prog?.next && <p>Próximo treino: <strong>{prog.next.kg != null ? `${prog.next.kg} kg × ${prog.next.reps}` : `${prog.next.reps} repetições`}</strong> <span className="muted">— {prog.next.note}</span></p>}
      </Reveal>

      <Reveal className="card stack">
        <h2>Plano da semana</h2>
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
      </Reveal>

      <Reveal><h2>Recordes</h2><p className="muted small">Ordenados pela força estimada.</p>
        <div className="medals">{d.records.slice(0, 6).map((r, i) => <Tilt className="medal" key={r.exercise} max={10}><span className="muted small">{i + 1}.º</span><b>{r.kg} kg</b><span>× {r.reps}</span><strong>{r.exercise}</strong></Tilt>)}</div></Reveal>

      <Reveal className="card stack"><div className="card-head"><h2>Treinador</h2><button className="btn" onClick={askCoach} disabled={busy === "coach"}>{busy === "coach" ? <Spinner /> : "Pedir conselho"}</button></div>
        {coach ? <p className="big" style={{ whiteSpace: "pre-wrap" }}>{coach}</p> : <p className="muted">Comenta os teus números da última semana. Só envia contagens e tipos de exercício, nunca notas.</p>}</Reveal>
    </>
  );
}
