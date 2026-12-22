import { type ThreeEvent, useFrame } from "@react-three/fiber";
import { useMemo, useRef } from "react";
import * as THREE from "three";
import { Anchor, BEFORE_LABELS, type Labels, PALETTE, type Scroll, Stage, ease, scrollAt, usePointer, useTheme } from "./kit";

export interface Arc { id: string; from: number; to: number; color: string }  // horas, 0 a 24
const R = 2.1, TAU = Math.PI * 2;
const angle = (h: number) => Math.PI / 2 - (h / 24) * TAU;  // meia-noite em cima, no sentido dos ponteiros
const at = (h: number, r = R, z = 0): [number, number, number] => [Math.cos(angle(h)) * r, Math.sin(angle(h)) * r, z];

function Band({ from, to, color, tube, z = 0, glow = 0, ...events }: { from: number; to: number; color: string; tube: number; z?: number; glow?: number } & { onPointerOver?: (e: ThreeEvent<PointerEvent>) => void; onPointerOut?: () => void; onClick?: (e: ThreeEvent<MouseEvent>) => void }) {
  const sweep = Math.max(0.02, ((to - from) / 24) * TAU);
  const mat = <meshStandardMaterial color={color} emissive={color} emissiveIntensity={glow} roughness={0.35} metalness={0.25} />;
  return (
    <group position={[0, 0, z]} {...events}>
      <mesh rotation={[0, 0, angle(to)]} castShadow><torusGeometry args={[R, tube, 24, Math.max(8, Math.ceil(sweep * 26)), sweep]} />{mat}</mesh>
      {[from, to].map((h) => <mesh key={h} position={at(h)}><sphereGeometry args={[tube, 20, 20]} />{mat}</mesh>)}
    </group>
  );
}

function Dial({ arcs, now, active, onActive, scroll, labels }: Omit<Props, "live">) {
  const root = useRef<THREE.Group>(null), dot = useRef<THREE.Mesh>(null);
  const intro = useRef(0);
  const pointer = usePointer();
  const theme = useTheme(), c = PALETTE[theme];
  const ticks = useMemo(() => Array.from({ length: 24 }, (_, h) => h), []);
  useFrame(({ clock }, dt) => {
    intro.current = ease(intro.current, 1, 2.6, dt);
    const g = root.current!, k = 1 - intro.current, s = Math.max(0, scrollAt(scroll, 0) - 0.5) * 2;
    g.rotation.x = ease(g.rotation.x, -0.78 - s * 0.45 + pointer.current.y * 0.12, 5, dt);
    g.rotation.y = ease(g.rotation.y, pointer.current.x * 0.22, 5, dt);
    g.rotation.z = k * 2.4 + s * 1.1;
    g.scale.setScalar(0.8 + intro.current * 0.2);
    dot.current!.scale.setScalar(1 + Math.sin(clock.elapsedTime * 2) * 0.06);
  }, BEFORE_LABELS);
  return (
    <group ref={root} rotation={[-0.72, 0, 0]}>
      <mesh receiveShadow><torusGeometry args={[R, 0.05, 16, 160]} /><meshStandardMaterial color={c.track} roughness={0.6} metalness={0.3} /></mesh>
      {now > 0.1 && <Band from={0} to={now} color={c.idle} tube={0.058} />}
      {ticks.map((h) => <mesh key={h} position={at(h, R - 0.36)} rotation={[0, 0, angle(h)]}><boxGeometry args={[h % 6 ? 0.07 : 0.17, 0.018, 0.018]} /><meshStandardMaterial color={c.idle} /></mesh>)}
      {arcs.map((a) => (
        <Band key={a.id} from={a.from} to={a.to} color={a.color} tube={active === a.id ? 0.19 : 0.145} z={active === a.id ? 0.16 : 0.06} glow={active === a.id ? 0.45 : 0.12}
          onPointerOver={(e) => { e.stopPropagation(); onActive(a.id); }} onPointerOut={() => onActive(null)} onClick={(e) => { e.stopPropagation(); onActive(a.id); }} />
      ))}
      <mesh ref={dot} position={at(now, R, 0.12)}><sphereGeometry args={[0.13, 32, 32]} /><meshStandardMaterial color={c.text} emissive={c.text} emissiveIntensity={theme === "dark" ? 0.7 : 0} roughness={0.3} /></mesh>
      {[0, 6, 12, 18].map((h, i) => <Anchor key={h} at={at(h, R + 0.42)} labels={labels} index={i} />)}
    </group>
  );
}

interface Props { live: boolean; arcs: Arc[]; now: number; active: string | null; onActive: (id: string | null) => void; scroll?: Scroll; labels: Labels }
export default function DayDial({ live, ...p }: Props) {
  return <Stage live={live} camera={{ position: [0, 0, 6.9], fov: 42 }}><Dial {...p} /></Stage>;
}
