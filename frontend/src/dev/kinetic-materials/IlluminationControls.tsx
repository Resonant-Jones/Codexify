import { SunMedium } from "lucide-react";
import { memo, useLayoutEffect, useMemo, useRef, useState, type CSSProperties } from "react";

import {
  cueWeight, environmentalLight, estimateIllumination, mapSide, mixLight, neutral, studio,
  type Estimate, type Light,
} from "./illumination";
import { analysisFrame, sampleWallpaper, type Placement, type Wallpaper } from "./wallpaper";

const modes = ["Manual", "Wallpaper", "Blended"] as const;
type Settings = { mode: typeof modes[number]; blend: number; color: number };
export const initialEnvironment: Settings = { mode: "Manual", blend: 50, color: 35 };
type Reading = { estimate: Estimate | null; duration: number; aspect: number };
const transitionMs = 220;

// The scene is the actual CSS viewport, including the split in Compare.
// Keep only the current crop. No map or decoded file survives its owner.
export function useAnalysis(stage: HTMLDivElement | null, view: string, source: Wallpaper, placement: Placement) {
  const [reading, setReading] = useState<Reading | null>(null);
  const last = useRef<{ source: Wallpaper; crop: string } | null>(null);

  useLayoutEffect(() => {
    const scene = stage?.querySelector<HTMLElement>(".km-experiment") ?? stage?.querySelector<HTMLElement>(".km-scene");
    if (!scene) return;
    let timer: number | undefined;
    const image = typeof source === "string" ? new Image() : source;
    if (last.current?.source !== source) {
      last.current = null;
      setReading(null);
    }
    function unavailable() {
      setReading({ estimate: null, duration: 0, aspect: 1 });
    }
    function refresh() {
      window.clearTimeout(timer);
      const box = scene!.getBoundingClientRect();
      if (!box.width || !box.height || !image.naturalWidth || !image.naturalHeight) return;
      const frame = analysisFrame(box, image, placement);
      const crop = JSON.stringify(frame);
      if (last.current?.source === source && last.current.crop === crop) return;
      const read = () => {
        // A denied read is a settled result for this crop too. The initial
        // observer notification must not retry it or restore an older cue.
        last.current = { source, crop };
        const start = performance.now();
        try {
          const estimate = estimateIllumination(sampleWallpaper(image, frame), frame);
          setReading({ estimate, duration: performance.now() - start, aspect: frame.aspect });
        } catch {
          unavailable();
        }
      };
      // Fresh sources are already decoded. Collapse a drag or resize burst
      // to its final crop and cancel pending work on selection or unmount.
      if (!last.current) read();
      else timer = window.setTimeout(read, 70);
    }
    if (typeof source === "string") {
      image.onload = refresh;
      image.onerror = unavailable;
      image.src = source;
    } else refresh();
    const observer = typeof ResizeObserver === "function" ? new ResizeObserver(refresh) : null;
    observer?.observe(scene);
    if (!observer) window.addEventListener("resize", refresh);
    return () => {
      if (typeof source === "string") image.onload = image.onerror = null;
      window.clearTimeout(timer);
      observer?.disconnect();
      if (!observer) window.removeEventListener("resize", refresh);
    };
  }, [stage, view, source, placement]);
  return reading;
}

// Only a new reading initiates motion. Mode, blend and lamp edits are direct.
// Interrupt from the last displayed sample, never from a discarded target.
export function useLight(reading: Reading | null, settings: Settings, angle: number, light: number, enabled: boolean) {
  const amount = !enabled || settings.mode === "Manual" ? 0 : settings.mode === "Blended" ? settings.blend / 100 : 1;
  const target = useMemo(() => {
    const manual = { angle, light, highlight: neutral, ambientEdge: 0 };
    if (!amount) return manual;
    const environment = reading?.estimate ? environmentalLight(reading.estimate, settings.color / 100) : studio;
    return mixLight(manual, environment, amount);
  }, [reading, settings.color, angle, light, amount]);
  const [shown, setShown] = useState(target);
  const current = useRef(target);
  const previous = useRef(reading);

  useLayoutEffect(() => {
    if (!reading && amount) return;
    const from = current.current;
    const animate = amount && previous.current && previous.current !== reading && (
      from.angle !== target.angle || from.light !== target.light || from.ambientEdge !== target.ambientEdge ||
      from.highlight.some((v, i) => v !== target.highlight[i])
    );
    previous.current = reading;
    const display = (value: Light) => {
      current.current = value;
      setShown(value);
    };
    if (!animate) return display(target);
    const motion = window.matchMedia("(prefers-reduced-motion: reduce)");
    if (motion.matches) return display(target);
    const start = performance.now();
    let frame: number;
    function stop() {
      cancelAnimationFrame(frame);
      motion.removeEventListener("change", finish);
    }
    function finish() {
      stop();
      display(target);
    }
    function tick(now: number) {
      const t = Math.max(0, (now - start) / transitionMs);
      if (t >= 1) return finish();
      display(mixLight(from, target, t * t * (3 - 2 * t)));
      frame = requestAnimationFrame(tick);
    }
    motion.addEventListener("change", finish);
    frame = requestAnimationFrame(tick);
    return stop;
  }, [amount, reading, target]);
  return amount ? shown : null;
}

const percent = (value: number) => Math.round(value * 100) + "%";
const degrees = (value: number) => Math.round(value) % 360 + "°";

const Diagnostics = memo(function Diagnostics({ reading }: { reading: Reading | null }) {
  const cue = reading?.estimate;
  if (!cue) return <div className="km-meter km-unavailable">
    {reading ? "Pixels unavailable · Using studio light" : "Reading the visible wallpaper…"}
  </div>;
  const hex = "#" + cue.color.map(v => Math.round(v * 255).toString(16).padStart(2, "0")).join("").toUpperCase();
  const width = 100 * Math.min(1, reading.aspect);
  const height = 100 * Math.min(1, 1 / reading.aspect);
  return (
    <div className="km-meter" data-analysis-ms={reading.duration}>
      <svg viewBox="-50 -50 100 100" role="img" aria-label={cue.usable ?
        "Visible luminance and source at " + degrees(cue.direction) : "Visible luminance, no directional cue"}>
        <svg x={-width / 2} y={-height / 2} width={width} height={height}
          viewBox={`0 0 ${mapSide} ${mapSide}`} preserveAspectRatio="none" shapeRendering="crispEdges">
          {cue.luminance.map((v, i) => <rect key={i} x={i % mapSide} y={Math.floor(i / mapSide)}
            width="1" height="1" fill="white" fillOpacity={Math.sqrt(v)} />)}
        </svg>
        <circle r="39" fill="none" stroke="#a59eca" strokeDasharray="1 5.126" strokeWidth="3" />
        {cue.usable && <g transform={`rotate(${cue.direction})`} className="km-vector">
          <path d="M0 0H37M29 -7L37 0L29 7" stroke="#11101b" strokeWidth="7" />
          <path d="M0 0H37M29 -7L37 0L29 7" stroke="#e2d9ff" strokeWidth="3" />
        </g>}
        <circle r="4" stroke="#11101b" strokeWidth="2" fill="white" />
      </svg>
      <dl>
        <div><dt>Direction</dt><dd>{cue.usable ? degrees(cue.direction) : "—"}</dd></div>
        <div><dt>Confidence</dt><dd>{percent(cue.confidence)}</dd></div>
        <div><dt>Strength</dt><dd>{percent(cue.strength)}</dd></div>
        <div><dt>Ambient</dt><dd>{percent(cue.ambient)}</dd></div>
        <div><dt>Light color</dt><dd><i style={{ background: hex }} />{hex}</dd></div>
        <div><dt>Analysis</dt><dd>{reading.duration.toFixed(1)} ms</dd></div>
      </dl>
    </div>
  );
});

export function IlluminationControls({ settings, onChange, reading, disabled, optical, applied }: {
  settings: Settings; onChange: (value: Settings) => void; reading: Reading | null;
  disabled: boolean; optical: boolean; applied: Pick<Light, "angle" | "light">;
}) {
  const cue = reading?.estimate;
  const fallback = !reading ? "Sampling" : !cue?.usable ? "Studio fallback" :
    cueWeight(cue) < 1 ? "Partial studio" : "Directional";
  function slider(key: "blend" | "color", label: string, visible: string) {
    return <label className="km-slider">
      <span>{visible}</span>
      <input type="range" aria-label={label} min={0} max={100} value={settings[key]}
        aria-valuetext={settings[key] + "%"} disabled={disabled || (key === "color" && !optical)}
        style={{ "--value": settings[key] + "%" } as CSSProperties}
        onChange={event => onChange({ ...settings, [key]: event.currentTarget.valueAsNumber })} />
      <span aria-hidden="true">{settings[key]}%</span>
    </label>;
  }
  return (
    <section className="km-environment" aria-label="Environment">
      <div className="km-section-title">
        <h2><SunMedium size={18} aria-hidden="true" />Environment</h2>
        <span className="km-cue" data-usable={!!cue?.usable}>{fallback}</span>
      </div>
      <div role="group" aria-label="Illumination mode" className="km-choice">
        {modes.map(mode => <button type="button" key={mode} aria-pressed={settings.mode === mode} disabled={disabled}
          onClick={() => onChange({ ...settings, mode })}>{mode}</button>)}
      </div>
      <Diagnostics reading={reading} />
      {settings.mode === "Blended" && slider("blend", "Wallpaper blend", "Blend")}
      {settings.mode !== "Manual" && slider("color", "Environmental color influence", "Color mix")}
      <div className="km-source">{disabled ? "Environmental lighting inactive" : <>
        <span>{settings.mode === "Manual" ? "Manual light" : "Before tilt"}</span>
        <strong>{degrees(applied.angle)} · {Math.round(applied.light)}%</strong>
      </>}</div>
    </section>
  );
}
