import { useState } from "react";
import { install, useInstall } from "../pwa";
import { Icon, Sheet } from "./ui";

const KEY = "install-dismissed";

export function InstallSteps({ open, onClose }: { open: boolean; onClose: () => void }) {
  return (
    <Sheet open={open} onClose={onClose} title="Instalar no iPhone ou iPad">
      <ol className="steps">
        <li>Abre esta página no <strong>Safari</strong>.</li>
        <li>Toca em <strong>Partilhar</strong> (o quadrado com a seta para cima).</li>
        <li>Escolhe <strong>Adicionar ao ecrã principal</strong> e confirma.</li>
        <li>Abre a app pelo novo ícone e introduz a frase-passe.</li>
      </ol>
    </Sheet>
  );
}

/** Convite no ecrã Hoje. Desaparece quando a app está instalada ou quando é dispensado. */
export default function InstallCard() {
  const mode = useInstall();
  const [hidden, setHidden] = useState(() => localStorage.getItem(KEY) === "1");
  const [steps, setSteps] = useState(false);
  if (mode === "none" || hidden) return null;
  const dismiss = () => { localStorage.setItem(KEY, "1"); setHidden(true); };
  return (
    <div className="card install">
      <img src="/icon-192.png" alt="" width={44} height={44} />
      <div className="grow"><strong>Instala a app neste aparelho</strong><p className="muted small">Abre numa janela própria, a partir do seu ícone.</p></div>
      <div className="row">
        <button className="btn primary" onClick={() => (mode === "ios" ? setSteps(true) : install())}><Icon name="download" size={16} /> {mode === "ios" ? "Ver como" : "Instalar"}</button>
        <button className="icon-btn" onClick={dismiss} aria-label="Dispensar"><Icon name="close" size={18} /></button>
      </div>
      <InstallSteps open={steps} onClose={() => setSteps(false)} />
    </div>
  );
}
