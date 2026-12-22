import { useEffect, useState } from "react";
import { api } from "../api";
import { Icon } from "./ui";

export type Engine = "gemini" | "ollama";
interface Status { default: Engine; gemini: { ready: boolean; model: string }; ollama: { up: boolean; model: string; embedding: string } }

const KEY = "engine";
const listeners = new Set<(e: Engine) => void>();
let current: Engine = (localStorage.getItem(KEY) as Engine) || "gemini";

/** Motor escolhido (partilhado entre Documentos e Chat). Fica guardado neste aparelho. */
export function useEngine(): [Engine, (e: Engine) => void] {
  const [e, set] = useState<Engine>(current);
  useEffect(() => { listeners.add(set); return () => { listeners.delete(set); }; }, []);
  return [e, (next) => { current = next; localStorage.setItem(KEY, next); listeners.forEach((l) => l(next)); }];
}

export function EnginePicker({ label = "Motor" }: { label?: string }) {
  const [engine, setEngine] = useEngine();
  const [st, setSt] = useState<Status | null>(null);
  useEffect(() => { api<Status>("/api/engines").then(setSt).catch(() => {}); }, []);
  return (
    <div className="engine">
      <span className="muted small">{label}</span>
      <div className="toggle-group" role="radiogroup" aria-label={label}>
        <button role="radio" aria-checked={engine === "gemini"} className={`toggle ${engine === "gemini" ? "on" : ""}`} disabled={st ? !st.gemini.ready : false} onClick={() => setEngine("gemini")} title="Na nuvem (Google). Mais rápido e preciso.">Gemini</button>
        <button role="radio" aria-checked={engine === "ollama"} className={`toggle ${engine === "ollama" ? "on" : ""}`} disabled={st ? !st.ollama.up : false} onClick={() => setEngine("ollama")} title="No teu computador. Nada sai daqui."><Icon name="lock" size={12} /> Ollama</button>
      </div>
      {st && !st.ollama.up && <span className="muted small">Ollama desligado</span>}
      {engine === "ollama" && <span className="muted small">100 % local</span>}
    </div>
  );
}
