import { useFrame, useThree } from "@react-three/fiber";
import { useRef } from "react";
import * as THREE from "three";
import { Anchor, BEFORE_LABELS, type Labels, PALETTE, type Scroll, Stage, isStill, scrollAt, useSpin, useTheme } from "./kit";
import { Column } from "./Weeks";

export interface Muscle { name: string; sets: number; color: string }
const R = 1.75, TAU = Math.PI * 2;

/** Coluna = séries nas últimas 4 semanas; cor = há quantos dias o grupo não é treinado. */
function Ring({ items, active, onPick, labels, scroll }: Omit<Props, "live">) {
  const root = useRef<THREE.Group>(null), turn = useRef(-1.2);
  const spin = useSpin();
  const { size } = useThree();
  const c = PALETTE[useTheme()];
  const max = Math.max(1, ...items.map((m) => m.sets));
  const pos = (i: number, r = R): [number, number] => [Math.sin((i / items.length) * TAU) * r, Math.cos((i / items.length) * TAU) * r];
  useFrame((_, dt) => {
    const s = spin.current;
    if (!s.touched && !isStill()) turn.current += Math.min(dt, 0.05) * 0.12;  // gira devagar até lhe pegares
    root.current!.rotation.y = turn.current + s.angle + scrollAt(scroll, 0) * 0.8;
  }, BEFORE_LABELS);
  return (
    <group rotation={[0.1, 0, 0]} position={[0, -0.75, 0]} scale={Math.min(1, size.width / size.height / 1.12)}>
      <group ref={root}>
        <mesh rotation={[-Math.PI / 2, 0, 0]} receiveShadow><circleGeometry args={[R + 0.6, 96]} /><meshStandardMaterial color={c.track} roughness={0.7} metalness={0.2} transparent opacity={0.6} /></mesh>
        <mesh rotation={[-Math.PI / 2, 0, 0]}><torusGeometry args={[R + 0.6, 0.018, 12, 128]} /><meshStandardMaterial color={c.metal} metalness={0.9} roughness={0.25} /></mesh>
        {items.map((m, i) => { const [x, z] = pos(i); return <Column key={m.name} height={0.08 + (m.sets / max) * 1.9} width={0.5} color={m.color} active={active === m.name} glow={0.05} delay={i * 0.06} onPick={() => onPick(m.name)} position={[x, 0, z]} />; })}
        {items.map((m, i) => { const [x, z] = pos(i, R + 1.05), [bx, bz] = pos(i); return <Anchor key={m.name} at={[x, 0.02, z]} behind={[bx, 0.08 + (m.sets / max) * 1.9 + 0.28, bz]} labels={labels} index={i} />; })}
      </group>
    </group>
  );
}

interface Props { live: boolean; items: Muscle[]; active: string | null; onPick: (name: string) => void; labels: Labels; scroll?: Scroll }
export default function Muscles({ live, ...p }: Props) {
  return <Stage live={live} camera={{ position: [0, 2.7, 6.6], fov: 40 }}><Ring {...p} /></Stage>;
}
