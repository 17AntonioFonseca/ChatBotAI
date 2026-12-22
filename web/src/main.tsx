import { MotionConfig } from "motion/react";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { startServiceWorker } from "./pwa";
import { currentUi } from "./uimode";

// Cada interface traz os seus próprios estilos, por isso só se carrega a que está em uso.
const { default: App } = await (currentUi() === "classica" ? import("./classic/App") : import("./app/App"));

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <MotionConfig reducedMotion="user"><App /></MotionConfig>
  </StrictMode>,
);

if (import.meta.env.PROD) startServiceWorker();
