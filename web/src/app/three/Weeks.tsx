import { useFrame, useThree } from "@react-three/fiber";
import { useEffect, useMemo, useRef } from "react";
import * as THREE from "three";
import { RoundedBoxGeometry } from "three/examples/jsm/geometries/RoundedBoxGeometry.js";
import { Anchor, BEFORE_LABELS, type Labels, PALETTE, type Scroll, Stage, ease, scrollAt, useSpin, useTheme } from "./kit";

const GAP = 0.62, TOP = 2.5;

export function Column({ height, width, color, active, delay, onPick, position, glow = 0 }: { height: number; width: number; color: string; active: boolean; delay: number; onPick: () => void; position: [number, number, number]; glow?: number }) {
  // Geometria à altura real (cantos sem deformar); ao mudar de medida, parte da altura que já estava no ecrã.
  const geo = useMemo(() => { const g = new RoundedBoxGeometry(width, height, width, 5, Math.min(height / 2.1, 0.075)); g.translate(0, height / 2, 0); return g; }, [width, height]);
  const shown = useRef(0.02);
  useEffect(() => () => geo.dispose(), [geo]);
  const mesh = useRef<THREE.Mesh>(null), mat = useRef<THREE.MeshStandardMaterial>(null);
  const wait = useRef(delay), target = useMemo(() => new THREE.Color(color), [color]);
  useFrame((_, dt) => {
    if ((wait.current -= Math.min(dt, 0.05)) > 0 && !matchMedia("(prefers-reduced-motion: reduce)").matches) { mesh.current!.scale.y = 0.001; return; }
    const m = mesh.current!;
    shown.current = ease(shown.current, height, 5, dt);
    m.scale.y = shown.current / height;
    m.scale.x = m.scale.z = ease(m.scale.x, active ? 1.12 : 1, 10, dt);
    mat.current!.color.lerp(target, ease(0, 1, 8, dt));
    mat.current!.emissive.copy(mat.current!.color);
    mat.current!.emissiveIntensity = ease(mat.current!.emissiveIntensity, active ? 0.3 : glow, 8, dt);
  });
  return (
    <mesh ref={mesh} geometry={geo} position={position} castShadow receiveShadow
      onPointerOver={(e) => { e.stopPropagation(); if (e.pointerType === "mouse") onPick(); }} onClick={(e) => { e.stopPropagation(); onPick(); }}>
      <meshStandardMaterial ref={mat} color={color} roughness={0.32} metalness={0.2} />
    </mesh>
  );
}

function Bars({ values, active, onPick, labels, scroll }: Omit<Props, "live">) {
  const root = useRef<THREE.Group>(null);
  const { size } = useThree();
  const spin = useSpin(0.7);
  const c = PALETTE[useTheme()];
  const max = Math.max(1, ...values), w = values.length * GAP;
  const fit = Math.min(1, size.width / size.height / 1.72);  // em ecrãs estreitos encolhe para caber tudo
  useFrame((_, dt) => {
    const g = root.current!;
    g.rotation.y = ease(g.rotation.y, -0.36 + spin.current.angle + (scrollAt(scroll, 0.5) - 0.5) * 0.7, 7, dt);
  }, BEFORE_LABELS);
  return (
    <group ref={root} rotation={[0, -0.5, 0]} position={[0, -1.15, 0]} scale={fit}>
      {values.map((v, i) => <Column key={i} height={v ? 0.12 + (v / max) * TOP : 0.05} width={0.44} color={active === i ? c.accent : c.idle} active={active === i} delay={i * 0.045} onPick={() => onPick(i)} position={[i * GAP - w / 2 + GAP / 2, 0, 0]} />)}
      <mesh rotation={[-Math.PI / 2, 0, 0]} receiveShadow><planeGeometry args={[30, 30]} /><shadowMaterial opacity={0.22} /></mesh>
      {values.map((_, i) => i % 3 === 0 && <Anchor key={i} at={[i * GAP - w / 2 + GAP / 2, -0.1, 0.62]} labels={labels} index={i} />)}
    </group>
  );
}

interface Props { live: boolean; values: number[]; active: number; onPick: (i: number) => void; labels: Labels; scroll?: Scroll }
export default function Weeks({ live, ...p }: Props) {
  return <Stage live={live} camera={{ position: [0, 1.7, 7.6], fov: 34 }}><Bars {...p} /></Stage>;
}
