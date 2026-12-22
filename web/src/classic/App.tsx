import { AnimatePresence, LayoutGroup, motion } from "motion/react";
import { useCallback, useEffect, useMemo, useState } from "react";
import { addDays, api, eventsUrl, startOfWeek } from "../api";
import Agenda from "./Agenda";
import Assistant from "./Assistant";
import Docs from "./Docs";
import { InstallSteps } from "./Install";
import Palette, { type Command } from "./Palette";
import { install, useInstall, useUpdate } from "../pwa";
import Today from "./Today";
import Training from "./Training";
import { switchUi } from "../uimode";
import { Icon, Spinner, spring } from "./ui";
import "./styles.css";

const TABS = [
  { id: "hoje", label: "Hoje", icon: "today" },
  { id: "agenda", label: "Agenda", icon: "agenda" },
  { id: "treino", label: "Treino", icon: "training" },
  { id: "docs", label: "Docs", icon: "docs" },
  { id: "chat", label: "Chat", icon: "chat" },
];

function Unlock({ exists, onDone }: { exists: boolean; onDone: () => void }) {
  const [pass, setPass] = useState("");
  const [again, setAgain] = useState("");
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (!exists && pass !== again) return setErr("As frases não coincidem.");
    setBusy(true); setErr("");
    try { await api(exists ? "/api/auth/unlock" : "/api/auth/create", { body: { passphrase: pass } }); onDone(); }
    catch (x: any) { setErr(x.message); } finally { setBusy(false); }
  }
  return (
    <div className="unlock">
      <motion.form className="unlock-card" onSubmit={submit} initial={{ opacity: 0, y: 20, scale: 0.97 }} animate={{ opacity: 1, y: 0, scale: 1 }} transition={spring}>
        <motion.div className="orb" animate={{ scale: [1, 1.06, 1] }} transition={{ duration: 4, repeat: Infinity, ease: "easeInOut" }} />
        <div><h1>Personal Goat</h1><p className="muted">{exists ? "Introduz a tua frase-passe para abrir o cofre." : "Cria a frase-passe do teu cofre. Sem ela ninguém abre os teus dados, nem eu."}</p></div>
        <input type="password" autoFocus autoComplete={exists ? "current-password" : "new-password"} placeholder="Frase-passe" value={pass} onChange={(e) => setPass(e.target.value)} aria-label="Frase-passe" />
        {!exists && <input type="password" autoComplete="new-password" placeholder="Repete a frase-passe" value={again} onChange={(e) => setAgain(e.target.value)} aria-label="Repete a frase-passe" />}
        <AnimatePresence>{err && <motion.p className="error" initial={{ opacity: 0, x: -6 }} animate={{ opacity: 1, x: [0, -6, 6, -3, 0] }} exit={{ opacity: 0 }}>{err}</motion.p>}</AnimatePresence>
        <button className="btn primary" style={{ width: "100%", justifyContent: "center" }} disabled={busy || !pass}>{busy ? <Spinner /> : <Icon name="lock" size={16} />} {exists ? "Abrir" : "Criar cofre"}</button>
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
  useEffect(() => { document.documentElement.dataset.theme = theme || (matchMedia("(prefers-color-scheme: light)").matches ? "light" : "dark"); if (theme) localStorage.setItem("theme", theme);
    // A barra de título (PC) e a barra de estado (Android) seguem o tema da app.
    document.querySelector('meta[name="theme-color"]')?.setAttribute("content", getComputedStyle(document.documentElement).getPropertyValue("--bg").trim()); }, [theme]);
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
    { id: "theme", label: "Alternar tema claro/escuro", icon: "today", run: () => setTheme((x) => ((x || document.documentElement.dataset.theme) === "dark" ? "light" : "dark")) },
    { id: "ui", label: "Mudar para a interface nova", icon: "bolt", run: () => switchUi("nova") },
    { id: "lock", label: "Bloquear cofre", icon: "lock", run: lock },
    ...(installMode === "none" ? [] : [{ id: "install", label: "Instalar a app", icon: "download", run: startInstall }]),
  ], [installMode]); // eslint-disable-line react-hooks/exhaustive-deps

  if (!status) return (
    <div className="unlock">
      {offline ? (
        <div className="card stack" style={{ maxWidth: 360, textAlign: "center" }}>
          <h3>Sem ligação</h3>
          <p className="muted">{offline}</p>
          <button className="btn primary" style={{ justifyContent: "center" }} onClick={refresh}>Tentar de novo</button>
        </div>
      ) : <Spinner />}
    </div>
  );
  if (!status.unlocked) return <Unlock exists={status.exists} onDone={() => { refresh(); setRev((r) => r + 1); }} />;

  const page = { hoje: <Today go={setTab} />, agenda: <Agenda />, treino: <Training />, docs: <Docs />, chat: <Assistant onSaved={() => setRev((r) => r + 1)} /> }[tab] ?? <Today go={setTab} />;
  const when = offlineAt ? new Date(offlineAt).toLocaleString("pt-PT", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" }) : "";
  return (
    <LayoutGroup>
      {offlineAt && <div className="offline-pill" role="status">Offline · dados de {when}</div>}
      <div className={`app ${offlineAt ? "offline" : ""}`}>
        <nav className="side" aria-label="Principal">
          <div className="brand"><i /> Personal Goat</div>
          {TABS.map((t) => (
            <button key={t.id} className={`nav-item ${tab === t.id ? "on" : ""}`} onClick={() => setTab(t.id)} aria-current={tab === t.id ? "page" : undefined}>
              {tab === t.id && <motion.span layoutId="pill" className="nav-pill" transition={spring} />}
              <Icon name={t.icon} /><span>{t.label}</span>
            </button>
          ))}
          <div className="spacer" />
          {installMode !== "none" && <button className="nav-item" onClick={startInstall}><Icon name="download" /><span>Instalar app</span></button>}
          <button className="nav-item" onClick={() => setPalette(true)}><Icon name="search" /><span>Comandos</span><span className="kbd">Ctrl K</span></button>
          <button className="nav-item" onClick={lock}><Icon name="lock" /><span>Bloquear</span></button>
        </nav>
        <main>
          <motion.div key={tab + rev} initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.14 }}>{page}</motion.div>
          <p style={{ textAlign: "center", marginTop: 28 }}><button className="btn" onClick={() => switchUi("nova")}><Icon name="bolt" size={16} /> Mudar para a interface nova</button></p>
        </main>
        <nav className="tabbar" aria-label="Principal">
          {TABS.map((t) => (
            <button key={t.id} className={tab === t.id ? "on" : ""} onClick={() => setTab(t.id)} aria-current={tab === t.id ? "page" : undefined}>
              <span className="tab-ico">
                {tab === t.id && <motion.span layoutId="tabpill" className="tab-pill" transition={spring} />}
                <Icon name={t.icon} />
              </span>
              <span>{t.label}</span>
            </button>
          ))}
        </nav>
      </div>
      <InstallSteps open={steps} onClose={() => setSteps(false)} />
      {update && <div className="update" role="status"><span>Há uma versão nova.</span><button className="btn primary" onClick={() => location.reload()}>Atualizar</button></div>}
      <Palette open={palette} onClose={() => setPalette(false)} commands={commands} />
      <AnimatePresence>{toastText && <motion.div className="toast" initial={{ opacity: 0, y: 14 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: 8 }} role="status">{toastText}</motion.div>}</AnimatePresence>
    </LayoutGroup>
  );
}
