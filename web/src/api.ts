const HEADERS = { "X-Requested-With": "docuchat" };

export class ApiError extends Error {
  constructor(public status: number, message: string) { super(message); }
}

async function fail(r: Response): Promise<never> {
  let detail = "Algo correu mal.";
  try { const j = await r.json(); detail = typeof j.detail === "string" ? j.detail : (j.detail?.[0]?.msg ?? detail); } catch { /* sem corpo */ }
  if (r.status === 401) window.dispatchEvent(new Event("dc:locked"));
  throw new ApiError(r.status, detail);
}

// Últimas leituras, só em memória (desaparecem ao fechar a app e ao bloquear o cofre).
// Servem para mostrar logo o ecrã ao mudar de separador, enquanto os dados novos chegam.
const memo = new Map<string, unknown>();
export function peek<T>(path: string): T | null { return (memo.get(path) as T | undefined) ?? null; }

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
    throw new ApiError(0, "Não consegui ligar ao servidor. O PC está ligado e o Tailscale ativo?");
  } finally { clearTimeout(timer); }
  if (!r.ok) await fail(r);
  const data = await r.json();
  if (method === "GET") memo.set(path, data);
  if (path === "/api/auth/lock" || (path === "/api/auth/status" && data && data.unlocked === false)) memo.clear();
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
export const startOfWeek = (d: Date) => { const x = new Date(d.getFullYear(), d.getMonth(), d.getDate()); x.setDate(x.getDate() - ((x.getDay() + 6) % 7)); return x; };
export const WD = ["Seg", "Ter", "Qua", "Qui", "Sex", "Sáb", "Dom"];
export const fmtDay = (d: Date) => d.toLocaleDateString("pt-PT", { weekday: "long", day: "numeric", month: "long" });
export const minutesLabel = (m: number) => (m >= 60 ? `${Math.floor(m / 60)} h${m % 60 ? ` ${m % 60} min` : ""}` : `${m} min`);

export interface Occ { event_id: string; title: string; kind: string; start: string; end: string; recurring: boolean; notes: string }
export interface Task { id: string; title: string; due: string | null; done: boolean; priority: number; notes: string }
export interface Draft { id?: string; title: string; kind: string; start: string; end: string; rrule: string | null; reminder_min: number | null; notes: string; exdates?: string[] }
