import react from "@vitejs/plugin-react";
import { type Plugin, defineConfig } from "vite";

/** Escreve no index.html a lista de todos os ficheiros da app: o service worker lê-a para guardar tudo e abrir offline. */
const listAppFiles = (): Plugin => ({
  name: "lista-ficheiros",
  transformIndexHtml: {
    order: "post",
    handler: (_, ctx) => ctx.bundle
      ? [{ tag: "meta", attrs: { name: "app-files", content: Object.keys(ctx.bundle).filter((f) => f.startsWith("assets/")).map((f) => `/${f}`).join(" ") }, injectTo: "head" }]
      : [],
  },
});

export default defineConfig({
  plugins: [react(), listAppFiles()],
  build: { target: "es2022", chunkSizeWarningLimit: 1200 },
  server: { proxy: { "/api": "http://127.0.0.1:8000", "/ics": "http://127.0.0.1:8000" } },
});
