import { Component, type ReactNode, Suspense, useEffect, useRef, useState } from "react";

let webgl: boolean | null = null;
function hasWebgl() {
  if (webgl === null) {
    try { const gl = document.createElement("canvas").getContext("webgl2"); webgl = !!gl; gl?.getExtension("WEBGL_lose_context")?.loseContext(); } catch { webgl = false; }
  }
  return webgl;
}

class Boundary extends Component<{ fallback: ReactNode; children: ReactNode }, { failed: boolean }> {
  state = { failed: false };
  static getDerivedStateFromError() { return { failed: true }; }
  render() { return this.state.failed ? this.props.fallback : this.props.children; }
}

/** Moldura de uma cena 3D: só desenha enquanto está à vista e, sem WebGL, mostra a alternativa em 2D. */
export default function Scene({ className = "", label, fallback = null, overlay, children }: { className?: string; label?: string; fallback?: ReactNode; overlay?: ReactNode; children: (live: boolean) => ReactNode }) {
  const box = useRef<HTMLDivElement>(null);
  const [live, setLive] = useState(false);
  const [seen, setSeen] = useState(false);
  useEffect(() => {
    const io = new IntersectionObserver(([e]) => { setLive(e.isIntersecting); if (e.isIntersecting) setSeen(true); }, { rootMargin: "80px" });
    io.observe(box.current!);
    return () => io.disconnect();
  }, []);
  if (!hasWebgl()) return <>{fallback}</>;
  return (
    <Boundary fallback={fallback}>
      <div ref={box} className={`stage ${className}`} role={label ? "img" : undefined} aria-label={label} aria-hidden={label ? undefined : true}>
        {seen && <Suspense fallback={null}>{children(live)}</Suspense>}
        {overlay}
      </div>
    </Boundary>
  );
}
