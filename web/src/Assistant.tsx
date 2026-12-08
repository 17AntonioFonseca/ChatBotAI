import Chat from "./Chat";
import { EnginePicker, useEngine } from "./engine";

const SUGGESTIONS = ["O que tenho amanhã?", "Marca aula de CSO às terças e quintas, 10h–12h", "Faz-me o plano de treino desta semana", "Quando estou livre esta semana?"];

export default function Assistant({ onSaved }: { onSaved: () => void }) {
  const [engine] = useEngine();
  return (
    <div className="page">
      <div className="stack"><h1>Assistente</h1><p className="muted">Pergunta sobre a agenda, os treinos ou os documentos. Eu escolho o caminho.</p>
        <EnginePicker label="Motor" />
        {engine === "ollama" && <p className="muted small">Com o Ollama só uso os documentos privados e as respostas são mais lentas.</p>}
        {engine === "gemini" && <p className="muted small">Com o Gemini os documentos privados (Ollama) ficam de fora.</p>}</div>
      <Chat key={engine} endpoint="/api/assistant" extra={{ provider: engine }} placeholder="Escreve uma mensagem…" onSaved={onSaved}
        hint={<div className="stack">{SUGGESTIONS.map((s) => <span key={s} className="chip" style={{ padding: "6px 12px", alignSelf: "flex-start" }}>{s}</span>)}</div>} />
    </div>
  );
}
