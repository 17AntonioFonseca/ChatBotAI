import { lazy, useState } from "react";
import Chat from "./Chat";
import { EnginePicker, useEngine } from "./engine";
import Scene from "./Scene";

const Vault = lazy(() => import("./three/Vault"));
const SUGGESTIONS = ["O que tenho amanhã?", "Marca aula de CSO às terças e quintas, 10h–12h", "Faz-me o plano de treino desta semana", "Quando estou livre esta semana?"];

export default function Assistant({ onSaved }: { onSaved: () => void }) {
  const [engine] = useEngine();
  const [busy, setBusy] = useState(false);
  const [started, setStarted] = useState(false);
  return (
    <div className={`assistant-page ${started ? "started" : ""}`}>
      <Scene className="assistant-scene">{(live) => <Vault live={live} mood={busy ? "busy" : "idle"} />}</Scene>
      <div className="assistant-head"><h1>{started ? "Assistente" : "Em que te ajudo?"}</h1>
        {!started && <p className="lead">Pergunta sobre a agenda, os treinos ou os documentos.</p>}
        <EnginePicker label="Motor" />
        {engine === "ollama" && <p className="muted small">Com o Ollama só uso os documentos privados e as respostas são mais lentas.</p>}
        {engine === "gemini" && <p className="muted small">Com o Gemini os documentos privados (Ollama) ficam de fora.</p>}</div>
      <Chat key={engine} endpoint="/api/assistant" extra={{ provider: engine }} placeholder="Escreve uma mensagem…" onSaved={onSaved} onBusy={setBusy} onStart={setStarted}
        hint={(pick) => <div className="suggestions">{SUGGESTIONS.map((s) => <button key={s} onClick={() => pick(s)}>{s}</button>)}</div>} />
    </div>
  );
}
