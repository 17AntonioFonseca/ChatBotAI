const HEADERS = { "X-Requested-With": "docuchat" };

export class ApiError extends Error {
  constructor(public status: number, message: string) { super(message); }
}

async function fail(r: Response): Promise<never> {
  let detail = "Algo correu mal.";
  try { const j = await r.json(); detail = typeof j.detail === "string" ? j.detail : (j.detail?.[0]?.msg ?? detail); } catch { /* sem corpo */ }
  if (r.status === 401) { forgetAll(); window.dispatchEvent(new Event("dc:locked")); }
  throw new ApiError(r.status, detail);
}

// Últimas leituras. Em memória servem para mostrar logo o ecrã ao mudar de separador.
// As de Hoje, Agenda e Treino ficam também neste aparelho, para a app abrir e mostrar a última versão
// quando o PC está desligado. Tudo isto se apaga ao bloquear o cofre.
const memo = new Map<string, unknown>();
const PREFIX = "pg:";
const KEEP = ["/api/today", "/api/agenda/events", "/api/agenda/tasks", "/api/training/dashboard", "/api/training/prefs"];
const keepable = (p: string) => KEEP.some((k) => p === k || p.startsWith(k + "?"));
type Saved = { t: number; d: unknown };

function stored(path: string): Saved | null {
  try { const v = localStorage.getItem(PREFIX + path); return v ? (JSON.parse(v) as Saved) : null; } catch { return null; }
}
function store(path: string, data: unknown) {
  try {
    localStorage.setItem(PREFIX + path, JSON.stringify({ t: Date.now(), d: data }));
    const keys = Object.keys(localStorage).filter((k) => k.startsWith(PREFIX) && k !== PREFIX + "unlocked");
    if (keys.length > 30) {  // guarda só as 30 mais recentes (semanas da Agenda acumulam-se)
      keys.map((k) => [k, (JSON.parse(localStorage.getItem(k) ?? "{}") as Saved).t ?? 0] as const)
        .sort((a, b) => a[1] - b[1]).slice(0, keys.length - 30).forEach(([k]) => localStorage.removeItem(k));
    }
  } catch { /* sem espaço: segue sem cópia */ }
}
export function forgetAll() {
  memo.clear();
  try { Object.keys(localStorage).filter((k) => k.startsWith(PREFIX)).forEach((k) => localStorage.removeItem(k)); } catch { /* */ }
}
export function peek<T>(path: string): T | null {
  if (memo.has(path)) return memo.get(path) as T;
  return keepable(path) ? ((stored(path)?.d as T | undefined) ?? null) : null;
}

let offlineSince: number | null = null;
function goOffline(t: number) { offlineSince = t; window.dispatchEvent(new CustomEvent("dc:offline", { detail: t })); }
function goOnline() { if (offlineSince !== null) { offlineSince = null; window.dispatchEvent(new Event("dc:online")); } }

export async function api<T = any>(path: string, init: { method?: string; body?: unknown; form?: FormData } = {}): Promise<T> {
  const method = init.method ?? (init.body || init.form ? "POST" : "GET");
  // Só as leituras têm limite de tempo; gravar, enviar ficheiros e pedir ao modelo podem demorar.
  const ctl = method === "GET" ? new AbortController() : null;
  const timer = ctl ? setTimeout(() => ctl.abort(), 15000) : 0;
  let r: Response;
  try {
    r = await fetch(path, {
      method,
      headers: init.form ? HEADERS : { ...HEADERS, "Content-Type": "application/json" },
      body: init.form ?? (init.body !== undefined ? JSON.stringify(init.body) : undefined),
      credentials: "same-origin",
      signal: ctl?.signal,
    });
  } catch {
    if (method === "GET") {  // sem ligação: mostra a última versão guardada, se houver
      if (path === "/api/auth/status" && localStorage.getItem(PREFIX + "unlocked") === "1") {
        goOffline(stored("/api/today")?.t ?? Date.now());
        return { exists: true, unlocked: true } as T;
      }
      const old = keepable(path) ? stored(path) : null;
      if (old) { goOffline(old.t); return old.d as T; }
    }
    throw new ApiError(0, "Não consegui ligar ao servidor. O PC está ligado e o Tailscale ativo?");
  } finally { clearTimeout(timer); }
  if (!r.ok) await fail(r);
  const data = await r.json();
  if (method === "GET") {
    memo.set(path, data);
    if (keepable(path)) store(path, data);
    goOnline();
  }
  if (path === "/api/auth/lock" || (path === "/api/auth/status" && data && data.unlocked === false)) forgetAll();
  if (path === "/api/auth/status" && data?.unlocked) { try { localStorage.setItem(PREFIX + "unlocked", "1"); } catch { /* */ } }
  return data;
}

/** Lê uma resposta NDJSON linha a linha (tokens a chegar). */
export async function* stream(path: string, body: unknown): AsyncGenerator<any> {
  const r = await fetch(path, { method: "POST", headers: { ...HEADERS, "Content-Type": "application/json" }, body: JSON.stringify(body) });
  if (!r.ok || !r.body) await fail(r);
  const reader = r.body!.getReader();
  const dec = new TextDecoder();
  let buf = "";
  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    buf += dec.decode(value, { stream: true });
    let i: number;
    while ((i = buf.indexOf("\n")) >= 0) {
      const l = buf.slice(0, i).trim();
      buf = buf.slice(i + 1);
      if (l) yield JSON.parse(l);
    }
  }
}

// ---- datas (hora local, sem fuso) ----
export const pad = (n: number) => String(n).padStart(2, "0");
export const iso = (d: Date) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
export const isoTime = (d: Date) => `${iso(d)}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
export const hhmm = (s: string) => s.slice(11, 16);
export const addDays = (d: Date, n: number) => { const x = new Date(d); x.setDate(x.getDate() + n); return x; };
export const eventsUrl = (monday: Date) => `/api/agenda/events?start=${iso(monday)}T00:00&end=${iso(addDays(monday, 7))}T00:00`;
export const startOfWeek = (d: Date) => { const x = new Date(d.getFullYear(), d.getMonth(), d.getDate()); x.setDate(x.getDate() - ((x.getDay() + 6) % 7)); return x; };
export const WD = ["Seg", "Ter", "Qua", "Qui", "Sex", "Sáb", "Dom"];
export const fmtDay = (d: Date) => d.toLocaleDateString("pt-PT", { weekday: "long", day: "numeric", month: "long" });
export const minutesLabel = (m: number) => (m >= 60 ? `${Math.floor(m / 60)} h${m % 60 ? ` ${m % 60} min` : ""}` : `${m} min`);

export interface Occ { event_id: string; title: string; kind: string; start: string; end: string; recurring: boolean; notes: string }
export interface Task { id: string; title: string; due: string | null; done: boolean; priority: number; notes: string }
export interface Draft { id?: string; title: string; kind: string; start: string; end: string; rrule: string | null; reminder_min: number | null; notes: string; exdates?: string[] }
