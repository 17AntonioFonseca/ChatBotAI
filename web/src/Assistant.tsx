import Chat from "./Chat";

const SUGGESTIONS = ["O que tenho amanhã?", "Marca aula de CSO às terças e quintas, 10h–12h", "Faz-me o plano de treino desta semana", "Quando estou livre esta semana?"];

export default function Assistant({ onSaved }: { onSaved: () => void }) {
  return (
    <div className="page">
      <div><h1>Assistente</h1><p className="muted">Pergunta sobre a agenda, os treinos ou os documentos. Eu escolho o caminho.</p></div>
      <Chat endpoint="/api/assistant" placeholder="Escreve uma mensagem…" onSaved={onSaved}
        hint={<div className="stack">{SUGGESTIONS.map((s) => <span key={s} className="chip" style={{ padding: "8px 14px", alignSelf: "flex-start" }}>{s}</span>)}</div>} />
    </div>
  );
}
