import { useFrame } from "@react-three/fiber";
import { useRef } from "react";
import * as THREE from "three";
import { PALETTE, Stage, ease, isStill, usePointer, useTheme } from "./kit";

export type VaultMood = "idle" | "busy" | "error" | "open";
const RINGS = [
  { r: 1.02, tube: 0.085, speed: [0.32, 0.21], start: [0.9, 0.3] },
  { r: 1.5, tube: 0.06, speed: [-0.2, 0.27], start: [1.9, 0.8] },
  { r: 1.95, tube: 0.042, speed: [0.14, -0.18], start: [0.5, 2.2] },
];
const settle = (a: number) => Math.round(a / Math.PI) * Math.PI;  // o anel é simétrico: basta a meia-volta mais próxima

/** O cofre: os anéis do logótipo soltos no espaço. Ao abrir alinham-se (formam o logótipo) e a câmara passa por dentro. */
function Rings({ mood, pulse }: { mood: VaultMood; pulse: number }) {
  const root = useRef<THREE.Group>(null), core = useRef<THREE.Mesh>(null);
  const rings = useRef<(THREE.Mesh | null)[]>([]);
  const st = useRef({ speed: 1, pulse, kick: 0, shake: 0, mood, opening: 0 });
  const pointer = usePointer();
  const theme = useTheme(), c = PALETTE[theme];
  useFrame(({ camera, clock }, dt) => {
    const s = st.current, d = Math.min(dt, 0.05);
    if (s.pulse !== pulse) { s.pulse = pulse; s.kick = 1; }
    if (s.mood !== mood) { s.mood = mood; if (mood === "error") s.shake = 1; }
    s.opening = mood === "open" ? s.opening + d : 0;
    const go = s.opening > 0.42 || (mood === "open" && isStill());  // primeiro alinham-se, só depois a câmara avança
    s.kick = ease(s.kick, 0, 6, d); s.shake = ease(s.shake, 0, 4, d);
    s.speed = ease(s.speed, mood === "busy" ? 6 : 1, 4, d);
    rings.current.forEach((m, i) => {
      if (!m) return;
      if (mood === "open") { m.rotation.x = ease(m.rotation.x, settle(m.rotation.x), 11, d); m.rotation.y = ease(m.rotation.y, settle(m.rotation.y), 11, d); }
      else if (!isStill()) { m.rotation.x += RINGS[i].speed[0] * d * (s.speed + s.kick * 5); m.rotation.y += RINGS[i].speed[1] * d * (s.speed + s.kick * 5); }
    });
    const g = root.current!;
    const calm = mood === "open" || isStill() ? 0 : 1;
    g.rotation.y = ease(g.rotation.y, pointer.current.x * 0.35 * calm, 4, d);
    g.rotation.x = ease(g.rotation.x, pointer.current.y * 0.25 * calm, 4, d);
    g.position.x = Math.sin(clock.elapsedTime * 38) * 0.14 * s.shake * calm;
    core.current!.scale.setScalar(go ? ease(core.current!.scale.x, 0.01, 7, d) : 1 + s.kick * 0.18);
    camera.position.z = ease(camera.position.z, go ? -1.5 : 6.6, go ? 3.4 : 3, d);
  });
  return (
    <group ref={root}>
      <mesh ref={core}>
        <sphereGeometry args={[0.44, 48, 48]} />
        <meshStandardMaterial color={theme === "dark" ? "#5b69f0" : c.accent} emissive={c.accent} emissiveIntensity={theme === "dark" ? 0.18 : 0.12} roughness={0.28} metalness={0.15} />
      </mesh>
      {RINGS.map((r, i) => (
        <mesh key={i} ref={(m) => { if (m && !rings.current[i]) m.rotation.set(r.start[0], r.start[1], 0); rings.current[i] = m; }}>
          <torusGeometry args={[r.r, r.tube, 32, 160]} />
          <meshStandardMaterial color={i ? c.metal : c.accent} metalness={0.95} roughness={0.2} />
        </mesh>
      ))}
    </group>
  );
}

export default function Vault({ live, mood = "idle", pulse = 0 }: { live: boolean; mood?: VaultMood; pulse?: number }) {
  return <Stage live={live} camera={{ position: [0, 0, 6.6], fov: 42 }}><Rings mood={mood} pulse={pulse} /></Stage>;
}
