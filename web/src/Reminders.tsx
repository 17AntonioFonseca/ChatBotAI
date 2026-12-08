import { useEffect, useState } from "react";
import { api } from "./api";
import { toast } from "./drafts";
import { Icon, Spinner } from "./ui";

const b64 = (s: string) => Uint8Array.from(atob(s.replace(/-/g, "+").replace(/_/g, "/").padEnd(Math.ceil(s.length / 4) * 4, "=")), (c) => c.charCodeAt(0));
const isIOS = /iPad|iPhone|iPod/.test(navigator.userAgent) || (navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1);
const standalone = matchMedia("(display-mode: standalone)").matches || (navigator as any).standalone === true;

export default function Reminders() {
  const [on, setOn] = useState(false);
  const [busy, setBusy] = useState(false);
  const supported = "serviceWorker" in navigator && "PushManager" in window && "Notification" in window;

  useEffect(() => {
    if (!supported) return;
    navigator.serviceWorker.getRegistration().then((r) => r?.pushManager.getSubscription()).then(async (s) => {
      const ok = !!s && Notification.permission === "granted";
      setOn(ok);
      if (ok) await api("/api/push/subscribe", { body: s!.toJSON() });  // volta a registar no servidor (idempotente)
    }).catch(() => {});
  }, [supported]);

  async function enable() {
    setBusy(true);
    try {
      if ((await Notification.requestPermission()) !== "granted") throw new Error("Permissão recusada. Ativa as notificações nas definições do aparelho.");
      const reg = await navigator.serviceWorker.ready;
      const { key } = await api<{ key: string }>("/api/push/key");
      const sub = (await reg.pushManager.getSubscription()) ?? (await reg.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: b64(key) }));
      await api("/api/push/subscribe", { body: sub.toJSON() });
      setOn(true);
      toast("Lembretes ativados neste aparelho");
    } catch (e: any) { toast(e.message); } finally { setBusy(false); }
  }
  async function disable() {
    const reg = await navigator.serviceWorker.getRegistration();
    const sub = await reg?.pushManager.getSubscription();
    if (sub) { await api("/api/push/unsubscribe", { body: { endpoint: sub.endpoint } }); await sub.unsubscribe(); }
    setOn(false);
  }
  async function test() {
    const r = await api<{ sent: number; subscriptions: number; error: string | null }>("/api/push/test", { method: "POST", body: {} });
    toast(r.sent ? "Enviei uma notificação de teste" : r.subscriptions === 0 ? "O servidor não tem este aparelho. Desativa e ativa os lembretes." : `Falhou o envio: ${r.error ?? "erro desconhecido"}`);
  }

  let hint = "";
  if (!window.isSecureContext) hint = "As notificações precisam de HTTPS. Abre a app pelo endereço https do Tailscale.";
  else if (isIOS && !standalone) hint = "No iPhone: toca em Partilhar → “Adicionar ao ecrã principal” e abre a app a partir desse ícone. Só assim o iOS permite notificações.";
  else if (!supported) hint = "Este navegador não suporta notificações.";

  return (
    <div className="stack">
      <h3>Lembretes</h3>
      <p className="muted small">Aviso antes de cada evento (ao tempo definido no evento) e um resumo das tarefas às 8h. Funcionam enquanto o cofre estiver aberto no PC.</p>
      {hint && <p className="warn">{hint}</p>}
      <div className="row">
        {on ? <><span className="tag ok">ativos</span><button className="btn" onClick={test}>Enviar teste</button><button className="btn" onClick={disable}>Desativar</button></>
          : <button className="btn primary" onClick={enable} disabled={busy || !!hint}>{busy ? <Spinner /> : <Icon name="bolt" size={16} />} Ativar lembretes</button>}
      </div>
    </div>
  );
}
