import { useSyncExternalStore } from "react";

// Instalação e atualizações da app. Os eventos do navegador podem chegar antes do primeiro ecrã, por isso são apanhados aqui.
interface InstallPrompt extends Event { prompt(): Promise<void>; userChoice: Promise<{ outcome: "accepted" | "dismissed" }> }

export const isIOS = /iPad|iPhone|iPod/.test(navigator.userAgent) || (navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1);
export const standalone = matchMedia("(display-mode: standalone)").matches || (navigator as any).standalone === true;

type Install = "none" | "prompt" | "ios";  // prompt: o navegador instala com um toque; ios: só à mão, pelo menu Partilhar
let prompt: InstallPrompt | null = null;
let update = false;
const subs = new Set<() => void>();
const changed = () => subs.forEach((f) => f());
const subscribe = (f: () => void) => { subs.add(f); return () => { subs.delete(f); }; };

window.addEventListener("beforeinstallprompt", (e) => { e.preventDefault(); prompt = e as InstallPrompt; changed(); });
window.addEventListener("appinstalled", () => { prompt = null; changed(); });

export const useInstall = (): Install => useSyncExternalStore(subscribe, () => (standalone ? "none" : prompt ? "prompt" : isIOS ? "ios" : "none"));
export const useUpdate = () => useSyncExternalStore(subscribe, () => update);

export async function install() {
  const p = prompt;
  if (!p) return;
  prompt = null;  // cada convite do navegador só serve uma vez
  await p.prompt();
  await p.userChoice;
  changed();
}

const CHECK_EVERY = 10 * 60_000;
export function startServiceWorker() {
  if (!("serviceWorker" in navigator)) return;
  const sw = navigator.serviceWorker;
  sw.addEventListener("message", (e) => { if (e.data?.type === "update") { update = true; changed(); } });
  sw.register("/sw.js").catch(() => {});
  // A app instalada pode ficar aberta dias: ao voltar a ela, vê se há versão nova.
  let last = Date.now();
  document.addEventListener("visibilitychange", () => {
    if (document.visibilityState !== "visible" || Date.now() - last < CHECK_EVERY) return;
    last = Date.now();
    sw.controller?.postMessage({ type: "check" });
  });
}
