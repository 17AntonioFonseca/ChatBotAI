import { Canvas, useFrame, useThree } from "@react-three/fiber";
import type { MotionValue } from "motion/react";
import { type ReactNode, type RefObject, createContext, useContext, useEffect, useMemo, useRef, useState } from "react";
import * as THREE from "three";
import { RoomEnvironment } from "three/examples/jsm/environments/RoomEnvironment.js";

const reducedQuery = matchMedia("(prefers-reduced-motion: reduce)");
export const isStill = () => reducedQuery.matches;

/** Aproxima `from` de `to` de forma suave e independente dos fps. Com movimento reduzido salta logo para o fim. */
export const ease = (from: number, to: number, speed: number, dt: number) => (isStill() ? to : THREE.MathUtils.damp(from, to, speed, Math.min(dt, 0.05)));

export type Theme = "dark" | "light";
const ThemeCtx = createContext<Theme>("dark");
export const useTheme = () => useContext(ThemeCtx);
const readTheme = (): Theme => (document.documentElement.dataset.theme === "light" ? "light" : "dark");
export const PALETTE = {
  dark: { accent: "#8b97ff", idle: "#3a4054", track: "#232733", metal: "#aab2d8", text: "#f4f5f8" },
  light: { accent: "#4a56e2", idle: "#c3c8da", track: "#dfe2ea", metal: "#8f98c9", text: "#1d1d1f" },
};

function Environment() {
  const { gl, scene } = useThree();
  const theme = useTheme();
  useEffect(() => {
    const pmrem = new THREE.PMREMGenerator(gl);
    const rt = pmrem.fromScene(new RoomEnvironment(), 0.04);
    scene.environment = rt.texture;
    return () => { scene.environment = null; rt.dispose(); pmrem.dispose(); };
  }, [gl, scene]);
  useEffect(() => { scene.environmentIntensity = theme === "dark" ? 0.55 : 0.9; }, [scene, theme]);
  return null;
}

export function Stage({ live, camera, children }: { live: boolean; camera: { position: [number, number, number]; fov: number }; children: ReactNode }) {
  const [theme, setTheme] = useState(readTheme);
  const [ready, setReady] = useState(false);
  useEffect(() => {
    const mo = new MutationObserver(() => setTheme(readTheme()));
    mo.observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme"] });
    return () => mo.disconnect();
  }, []);
  return (
    <Canvas dpr={[1, 1.75]} frameloop={!live ? "never" : isStill() ? "demand" : "always"} camera={camera} shadows="soft" gl={{ antialias: true, alpha: true, powerPreference: "low-power" }}
      onCreated={() => setReady(true)} style={{ opacity: ready ? 1 : 0, transition: "opacity .6s ease" }}>
      <ThemeCtx.Provider value={theme}>
        <Environment />
        <directionalLight position={[4, 8, 6]} intensity={theme === "dark" ? 1.6 : 2} castShadow shadow-mapSize={[1024, 1024]} shadow-camera-left={-6} shadow-camera-right={6} shadow-camera-top={6} shadow-camera-bottom={-6} shadow-radius={6} />
        {children}
      </ThemeCtx.Provider>
    </Canvas>
  );
}

/** Posição do rato em -1..1 na janela toda (a cena responde mesmo com texto por cima). */
export function usePointer() {
  const p = useRef({ x: 0, y: 0 });
  useEffect(() => {
    const move = (e: PointerEvent) => { if (e.pointerType === "mouse") p.current = { x: (e.clientX / innerWidth) * 2 - 1, y: (e.clientY / innerHeight) * 2 - 1 }; };
    window.addEventListener("pointermove", move);
    return () => window.removeEventListener("pointermove", move);
  }, []);
  return p;
}

/** Rodar com o dedo ou o rato: segue 1:1, larga com a velocidade do gesto e trava sozinho. */
export function useSpin(limit = Infinity) {
  const { gl, invalidate } = useThree();
  const spin = useRef({ angle: 0, velocity: 0, dragging: false, touched: false });
  useEffect(() => {
    const el = gl.domElement, s = spin.current;
    let lastX = 0, lastT = 0;
    const move = (e: PointerEvent) => {
      const d = (e.clientX - lastX) * 0.009, dt = Math.max(1, e.timeStamp - lastT) / 1000;
      const over = Math.abs(s.angle + d) > limit;
      s.angle += over ? d * 0.25 : d;  // no limite, resiste em vez de parar
      s.velocity = d / dt; lastX = e.clientX; lastT = e.timeStamp;
      if (Math.abs(d) > 0.004) s.touched = true;
      invalidate();
    };
    const up = (e: PointerEvent) => {
      s.dragging = false;
      if (e.timeStamp - lastT > 80 || isStill()) s.velocity = 0;
      window.removeEventListener("pointermove", move); window.removeEventListener("pointerup", up); window.removeEventListener("pointercancel", up);
    };
    const down = (e: PointerEvent) => {
      s.dragging = true; s.velocity = 0; lastX = e.clientX; lastT = e.timeStamp;
      window.addEventListener("pointermove", move); window.addEventListener("pointerup", up); window.addEventListener("pointercancel", up);
    };
    el.addEventListener("pointerdown", down);
    return () => { el.removeEventListener("pointerdown", down); window.removeEventListener("pointermove", move); window.removeEventListener("pointerup", up); window.removeEventListener("pointercancel", up); };
  }, [gl, invalidate, limit]);
  useFrame((_, dt) => {
    const s = spin.current;
    if (s.dragging) return;
    s.angle += s.velocity * Math.min(dt, 0.05);
    s.velocity = THREE.MathUtils.damp(s.velocity, 0, 3, dt);
    if (Math.abs(s.angle) > limit) { s.angle = ease(s.angle, Math.sign(s.angle) * limit, 8, dt); s.velocity = 0; }
  });
  return spin;
}

export type Labels = RefObject<(HTMLElement | null)[]>;
/** Prende uma etiqueta HTML a um ponto da cena: o texto fica nítido e legível em qualquer tamanho. `behind` é o ponto a usar quando roda para trás. */
export function Anchor({ at, behind, labels, index }: { at: [number, number, number]; behind?: [number, number, number]; labels: Labels; index: number }) {
  const ref = useRef<THREE.Object3D>(null);
  const v = useMemo(() => new THREE.Vector3(), []);
  useFrame(({ camera, size }) => {
    const el = labels.current[index];
    if (!el || !ref.current) return;
    ref.current.getWorldPosition(v);
    if (behind) {
      const t = THREE.MathUtils.smoothstep(-v.z, -0.6, 0.6);
      ref.current.parent!.localToWorld(v.set(at[0] + (behind[0] - at[0]) * t, at[1] + (behind[1] - at[1]) * t, at[2] + (behind[2] - at[2]) * t));
    }
    v.project(camera);
    el.style.transform = `translate(${((v.x + 1) / 2) * size.width}px, ${((1 - v.y) / 2) * size.height}px) translate(-50%, -50%)`;
  });
  return <object3D ref={ref} position={at} />;
}

export type Scroll = MotionValue<number>;
/** Posição do scroll para a cena; com movimento reduzido fica sempre no valor de repouso. */
export const scrollAt = (s: Scroll | undefined, rest: number) => (isStill() ? rest : s?.get() ?? rest);
/** As cenas atualizam-se antes das etiquetas, para o texto nunca ficar um fotograma atrás. */
export const BEFORE_LABELS = -1;
