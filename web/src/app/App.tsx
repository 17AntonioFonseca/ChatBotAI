import { AnimatePresence, LayoutGroup, motion, useMotionValueEvent, useScroll } from "motion/react";
import { lazy, useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { addDays, api, eventsUrl, startOfWeek } from "../api";
import { install, useInstall, useUpdate } from "../pwa";
import { switchUi } from "../uimode";
import Agenda from "./Agenda";
import Assistant from "./Assistant";
import Docs from "./Docs";
import { InstallSteps } from "./Install";
import Palette, { type Command } from "./Palette";
import Scene from "./Scene";
import Today from "./Today";
import Training from "./Training";
import type { VaultMood } from "./three/Vault";
import { Icon, Scroller, Spinner, flick, spring } from "./ui";
import "./styles.css";

const Vault = lazy(() => import("./three/Vault"));
const TABS = [
  { id: "hoje", label: "Hoje", icon: "today" },
  { id: "agenda", label: "Agenda", icon: "agenda" },
  { id: "treino", label: "Treino", icon: "training" },
  { id: "docs", label: "Docs", icon: "docs" },
  { id: "chat", label: "Chat", icon: "chat" },
];
const still = () => matchMedia("(prefers-reduced-motion: reduce)").matches;

function Unlock({ exists, onDone }: { exists: boolean; onDone: () => void }) {
  const [pass, setPass] = useState("");
  const [again, setAgain] = useState("");
  const [err, setErr] = useState("");
  const [mood, setMood] = useState<VaultMood>("idle");
  const busy = mood === "busy" || mood === "open";
  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (busy) return;
    if (!exists && pass !== again) { setMood("error"); return setErr("As frases não coincidem."); }
    setMood("busy"); setErr("");
    try {
      await api(exists ? "/api/auth/unlock" : "/api/auth/create", { body: { passphrase: pass } });
      setMood("open");  // os anéis alinham-se e a câmara passa por dentro antes de mostrar a app
      setTimeout(onDone, still() ? 0 : 1150);
    } catch (x: any) { setErr(x.message); setMood("error"); }
  }
  const type = (set: (v: string) => void) => (e: React.ChangeEvent<HTMLInputElement>) => { set(e.target.value); if (mood === "error") setMood("idle"); };
  return (
    <div className={`gate ${mood}`}>
      <Scene className="gate-scene">{(live) => <Vault live={live} mood={mood} pulse={pass.length + again.length} />}</Scene>
      <motion.form className="gate-form" onSubmit={submit} initial={{ opacity: 0, y: 30 }} animate={mood === "open" ? { opacity: 0, y: 40, scale: 0.94 } : { opacity: 1, y: 0, scale: 1 }} transition={{ ...spring, duration: 0.6 }}>
        <div><h1>Personal Goat</h1><p className="lead">{exists ? "O teu dia, os teus treinos e os teus documentos, num cofre só teu." : "Cria a frase-passe do teu cofre. Sem ela ninguém abre os teus dados, nem eu."}</p></div>
        <div className={`gate-field ${exists ? "" : "tall"}`}>
          <input type="password" autoFocus autoComplete={exists ? "current-password" : "new-password"} placeholder="Frase-passe" value={pass} onChange={type(setPass)} aria-label="Frase-passe" aria-invalid={!!err} aria-describedby="gate-error" />
          {!exists && <input type="password" autoComplete="new-password" placeholder="Repete a frase-passe" value={again} onChange={type(setAgain)} aria-label="Repete a frase-passe" />}
          <button className="btn primary" disabled={busy || !pass}>{busy ? <Spinner /> : exists ? "Abrir" : "Criar cofre"}</button>
        </div>
        <p className="error" id="gate-error" role="alert">{err}</p>
      </motion.form>
    </div>
  );
}

export default function App() {
  const [status, setStatus] = useState<{ exists: boolean; unlocked: boolean } | null>(null);
  const [tab, setTab] = useState(() => location.hash.slice(1) || "hoje");
  const [palette, setPalette] = useState(false);
  const [toastText, setToastText] = useState("");
  const [rev, setRev] = useState(0);
  const [theme, setTheme] = useState(() => localStorage.getItem("theme") ?? "");
  const installMode = useInstall();
  const update = useUpdate();
  const [steps, setSteps] = useState(false);
  const [offline, setOffline] = useState("");
  const [offlineAt, setOfflineAt] = useState<number | null>(null);

  const refresh = useCallback(() => api("/api/auth/status").then((s) => { setOffline(""); setStatus(s); }).catch((e) => { setOffline(e.message); }), []);
  // Ao voltar à app (ou quando a rede regressa) tenta outra vez, sem ficar preso no ecrã de espera.
  useEffect(() => {
    const again = () => { if (document.visibilityState === "visible") refresh(); };
    document.addEventListener("visibilitychange", again); window.addEventListener("online", again);
    return () => { document.removeEventListener("visibilitychange", again); window.removeEventListener("online", again); };
  }, [refresh]);
  useEffect(() => {
    const off = (e: Event) => setOfflineAt((e as CustomEvent<number>).detail);
    const on = () => { setOfflineAt(null); setRev((r) => r + 1); };  // voltou a ligação: recarrega o ecrã
    window.addEventListener("dc:offline", off); window.addEventListener("dc:online", on);
    return () => { window.removeEventListener("dc:offline", off); window.removeEventListener("dc:online", on); };
  }, []);
  // Assim que o cofre abre, guarda neste aparelho o que a app mostra offline, sem precisares de visitar cada separador.
  useEffect(() => {
    if (!status?.unlocked || offlineAt) return;
    const mon = startOfWeek(new Date());
    Promise.allSettled([api("/api/today"), api("/api/agenda/tasks"), api(eventsUrl(mon)), api(eventsUrl(addDays(mon, 7))), api("/api/training/dashboard"), api("/api/training/prefs")]);
  }, [status?.unlocked]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { refresh(); const lock = () => setStatus((s) => s && { ...s, unlocked: false }); window.addEventListener("dc:locked", lock); return () => window.removeEventListener("dc:locked", lock); }, [refresh]);
  useEffect(() => {
    document.documentElement.dataset.theme = theme || (matchMedia("(prefers-color-scheme: light)").matches ? "light" : "dark");
    if (theme) localStorage.setItem("theme", theme);
    // A barra de título (PC) e a barra de estado (Android) seguem o tema da app.
    document.querySelector('meta[name="theme-color"]')?.setAttribute("content", getComputedStyle(document.documentElement).getPropertyValue("--bg").trim());
  }, [theme]);
  useEffect(() => { location.hash = tab; }, [tab]);
  useEffect(() => { const h = () => setTab(location.hash.slice(1) || "hoje"); window.addEventListener("hashchange", h); return () => window.removeEventListener("hashchange", h); }, []);
  useEffect(() => {
    let t: number;
    const show = (e: Event) => { setToastText((e as CustomEvent).detail); clearTimeout(t); t = window.setTimeout(() => setToastText(""), 2600); };
    const key = (e: KeyboardEvent) => { if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") { e.preventDefault(); setPalette((p) => !p); } };
    window.addEventListener("dc:toast", show); window.addEventListener("keydown", key);
    return () => { window.removeEventListener("dc:toast", show); window.removeEventListener("keydown", key); };
  }, []);

  const lock = async () => { await api("/api/auth/lock", { method: "POST", body: {} }); refresh(); };
  const startInstall = () => (installMode === "ios" ? setSteps(true) : install());
  const commands = useMemo<Command[]>(() => [
    ...TABS.map((t) => ({ id: t.id, label: `Ir para ${t.label}`, icon: t.icon, run: () => setTab(t.id) })),
    { id: "theme", label: "Alternar tema claro/escuro", icon: "theme", run: () => setTheme((x) => ((x || document.documentElement.dataset.theme) === "dark" ? "light" : "dark")) },
    { id: "ui", label: "Voltar à interface clássica", icon: "layers", run: () => switchUi("classica") },
    ...(installMode === "none" ? [] : [{ id: "install", label: "Instalar a app", icon: "download", run: startInstall }]),
    { id: "lock", label: "Bloquear cofre", icon: "lock", run: lock },
  ], [installMode]); // eslint-disable-line react-hooks/exhaustive-deps

  if (!status) return (
    <div className="gate">
      {offline ? (
        <div className="gate-form"><h1>Sem ligação</h1><p className="lead">{offline}</p><button className="btn primary" onClick={refresh}>Tentar de novo</button></div>
      ) : <Spinner />}
    </div>
  );
  if (!status.unlocked) return <Unlock exists={status.exists} onDone={() => { refresh(); setRev((r) => r + 1); }} />;
  return (
    <>
      <Shell tab={TABS.some((t) => t.id === tab) ? tab : "hoje"} setTab={setTab} rev={rev} bump={() => setRev((r) => r + 1)} offlineAt={offlineAt} onMenu={() => setPalette(true)} />
      <InstallSteps open={steps} onClose={() => setSteps(false)} />
      <Palette open={palette} onClose={() => setPalette(false)} commands={commands} />
      {update && <div className="update" role="status"><span>Há uma versão nova.</span><button className="btn primary" onClick={() => location.reload()}>Atualizar</button></div>}
      <AnimatePresence>{toastText && <motion.div className="toast" initial={{ opacity: 0, y: 24, scale: 0.92, x: "-50%" }} animate={{ opacity: 1, y: 0, scale: 1, x: "-50%" }} exit={{ opacity: 0, y: 14, scale: 0.96, x: "-50%" }} transition={spring} role="status">{toastText}</motion.div>}</AnimatePresence>
    </>
  );
}

function Shell({ tab, setTab, rev, bump, offlineAt, onMenu }: { tab: string; setTab: (t: string) => void; rev: number; bump: () => void; offlineAt: number | null; onMenu: () => void }) {
  const main = useRef<HTMLElement>(null);
  const index = TABS.findIndex((t) => t.id === tab);
  const last = useRef(index), dir = useRef(1);
  if (last.current !== index) { dir.current = index > last.current ? 1 : -1; last.current = index; }
  const [compact, setCompact] = useState(false);  // a descer, a barra encolhe; a subir, volta
  const [scrolled, setScrolled] = useState(false);
  const { scrollY } = useScroll({ container: main });
  const from = useRef(0);
  useMotionValueEvent(scrollY, "change", (y) => {
    setScrolled(y > 90);
    if (y < 60) setCompact(false);
    if (Math.abs(y - from.current) < 24) return;
    setCompact(y > from.current && y > 120); from.current = y;
  });
  useLayoutEffect(() => { main.current?.scrollTo(0, 0); from.current = 0; setCompact(false); setScrolled(false); }, [tab]);
  const choose = (id: string) => (id === tab ? main.current?.scrollTo({ top: 0, behavior: still() ? "auto" : "smooth" }) : setTab(id));
  const when = offlineAt ? new Date(offlineAt).toLocaleString("pt-PT", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" }) : "";
  const page = { hoje: <Today go={setTab} />, agenda: <Agenda />, treino: <Training />, docs: <Docs />, chat: <Assistant onSaved={bump} /> }[tab];
  return (
    <Scroller.Provider value={main}>
      <motion.div className="shell" initial={{ opacity: 0, scale: 0.94 }} animate={{ opacity: 1, scale: 1 }} transition={{ ...spring, duration: 0.7 }}>
        <main ref={main}>
          <motion.div key={tab + rev} className="page" initial={{ opacity: 0, x: 70 * dir.current, rotateY: -7 * dir.current }} animate={{ opacity: 1, x: 0, rotateY: 0 }} transition={{ ...spring, duration: 0.55 }} style={{ transformPerspective: 1400 }}>{page}</motion.div>
        </main>
        <div className={`topbar ${scrolled ? "scrolled" : ""}`}>
          <button className="brand" onClick={() => choose("hoje")} aria-label="Personal Goat, ir para Hoje"><i /><span>Personal Goat</span></button>
          <strong className="topbar-title" aria-hidden>{TABS[index].label}</strong>
          <button className="round" onClick={onMenu} aria-label="Comandos" title="Comandos (Ctrl K)"><Icon name="search" size={18} /></button>
        </div>
        {offlineAt && <div className="offline-pill" role="status">Offline · dados de {when}</div>}
        <LayoutGroup id="dock">
          <nav className={`dock ${compact ? "compact" : ""}`} aria-label="Principal">
            {TABS.map((t) => (
              <button key={t.id} className={tab === t.id ? "on" : ""} onClick={() => choose(t.id)} aria-current={tab === t.id ? "page" : undefined}>
                {tab === t.id && <motion.span layoutId="dock-pill" className="dock-pill" transition={flick} />}
                <Icon name={t.icon} /><span>{t.label}</span>
              </button>
            ))}
          </nav>
        </LayoutGroup>
      </motion.div>
    </Scroller.Provider>
  );
}
