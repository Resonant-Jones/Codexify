import { useState, type CSSProperties, type ReactNode } from "react";
import {
  ChevronDown, Compass, Moon,
  RotateCcw, SlidersHorizontal, Sun, Type, Waves, type LucideIcon,
} from "lucide-react";
import { examples, Specimen, useReducedTransparency } from "./Specimen";
import {
  balanced, controls, formatValue, presets, type Axis, type Material,
  type Polarity, type Posture, type Rendering, type View,
} from "./material";
import type { RenderStatus } from "./renderer";
import { scenes, type Scene } from "./scenes";

function Choice<T extends string>({ label, values, value, change }: {
  label: string; values: readonly T[]; value: T; change: (next: T) => void;
}) {
  return (
    <div role="group" aria-label={label} className="km-choice">
      {values.map(item => (
        <button type="button" key={item} aria-pressed={value === item} onClick={() => change(item)}>
          {item === "Light" && <Sun size={15} />}{item === "Dark" && <Moon size={15} />}{item}
        </button>
      ))}
    </div>
  );
}

function Section({ title, icon: Icon, children, action }: {
  title: string; icon: LucideIcon; children: ReactNode; action?: ReactNode;
}) {
  return (
    <section className="km-section">
      <div className="km-section-title">
        <h3><Icon size={16} />{title}</h3>
        {action}
      </div>
      {children}
    </section>
  );
}

function Slider({ axis, material, change, disabled }: {
  axis: Axis; material: Material; change: (next: Material) => void; disabled: boolean;
}) {
  const [label, min, max, step] = controls[axis];
  const value = material[axis];
  const formatted = formatValue(axis, value);
  return (
    <label className="km-slider">
      <span>{label}</span>
      <input type="range" aria-label={label} min={min} max={max} step={step}
        value={value} aria-valuetext={formatted} disabled={disabled}
        onChange={event => change({ ...material, [axis]: event.currentTarget.valueAsNumber })}
        style={{ "--value": ((value - min) * 100 / (max - min)) + "%" } as CSSProperties} />
      <span aria-hidden="true">{formatted}</span>
    </label>
  );
}

function Mark() {
  return (
    <svg viewBox="0 0 40 40" width="38" height="38" fill="none" stroke="currentColor" strokeWidth="1.5" aria-hidden="true">
      {[0, 1, 2, 3, 4].map(i =>
        <ellipse key={i} cx="20" cy="20" rx="9" ry="18" transform={`rotate(${i * 24 - 48} 20 20)`} />
      )}
    </svg>
  );
}

export function Lab() {
  const [material, setMaterial] = useState(balanced);
  const [scene, setScene] = useState<Scene>("Dusk");
  const [view, setView] = useState<View>("Lab");
  const [theme, setTheme] = useState<Polarity>("Dark");
  const [posture, setPosture] = useState<Posture>("Composing");
  const [text, setText] = useState(examples[0]);
  const [showText, setShowText] = useState(true);
  const [rendering, setRendering] = useState<Rendering>("Automatic");
  const [status, setStatus] = useState<RenderStatus>("Loading");
  const [resetKey, setResetKey] = useState(0);
  const reduced = useReducedTransparency();
  const effective = reduced ? "Solid" : rendering;
  const readOnly = view === "Original";
  const solid = effective === "Solid";
  const optical = effective === "Automatic" && status !== "CSS fallback";
  const label = reduced ? "Reduced transparency" : solid ? "Solid" : readOnly ? "Original layer" :
    effective === "No WebGL" ? "CSS fallback" : status;
  const preset = Object.keys(presets).find(name => presets[name] === material) ?? "Custom";

  function choosePosture(next: Posture) {
    setPosture(next);
    setText(next === "Composing" ? examples[0] : "");
  }

  function reset() {
    setMaterial(balanced);
    setScene("Dusk");
    setView("Lab");
    setTheme("Dark");
    choosePosture("Composing");
    setShowText(true);
    setRendering("Automatic");
    setResetKey(key => key + 1);
  }

  function sliders(axes: Axis[], disabled = false) {
    return axes.map(axis => <Slider key={axis} axis={axis} material={material}
      change={setMaterial} disabled={disabled || readOnly} />);
  }

  const draft = {
    posture, text,
    setText: (value: string) => {
      setText(value);
      setPosture(value ? "Composing" : "Idle");
    },
  };
  const specimen = { scene, theme, draft, material, showText, rendering: effective, report: setStatus };

  return (
    <div className="km-studio">
      <header className="km-header">
        <Mark />
        <h1>Kinetic Materials Lab</h1>
        <span className="km-id">KM–01</span>
        <span className="km-status" role="status"><i />{label}</span>
        <button type="button" className="km-reset" onClick={reset}><RotateCcw size={15} />Reset</button>
      </header>
      <main className="km-layout">
        <section aria-label="Material preview" className="km-preview">
          <div className="km-bar">
            <Choice label="Comparison" values={["Lab", "Compare", "Original"]} value={view} change={setView} />
            <Choice label="Sample theme" values={["Light", "Dark"]} value={theme} change={setTheme} />
          </div>
          <div className="km-stage" data-view={view} key={resetKey}>
            {view !== "Lab" && <Specimen key="original" original {...specimen} />}
            {view !== "Original" && <Specimen key="lab" original={false} {...specimen} />}
          </div>
          <div className="km-bar km-posture">
            <button type="button" className="km-text-toggle" aria-pressed={showText}
              onClick={() => setShowText(visible => !visible)}><Type size={16} />Text</button>
            {showText && <Choice label="Text posture" values={["Idle", "Focus", "Composing"]} value={posture} change={choosePosture} />}
          </div>
          <div className="km-scenes" role="group" aria-label="Wallpaper">
            {(Object.keys(scenes) as Scene[]).map(name =>
              <button key={name} type="button" aria-pressed={name === scene} onClick={() => setScene(name)}>
                <span style={{ backgroundImage: `url("${scenes[name]}")` }} />{name}
              </button>
            )}
          </div>
          <div className="km-bar km-render">
            <label>Rendering
              <span className="km-select">
                <select aria-label="Rendering" value={effective} disabled={reduced}
                  onChange={event => setRendering(event.target.value as Rendering)}>
                  <option>Automatic</option><option>No WebGL</option><option>Solid</option>
                </select><ChevronDown size={15} />
              </span>
            </label>
            <span>{readOnly ? "Original settings are fixed" : reduced ? "System preference active" :
              solid ? "Opaque surface" : !optical ? "Refraction unavailable" : "Simulated orientation"}</span>
          </div>
        </section>
        <aside className="km-panel" aria-label="Material controls">
          <div className="km-panel-top">
            <h2><SlidersHorizontal size={17} />Material</h2>
            <span className="km-select">
              <select aria-label="Material preset" value={preset} disabled={readOnly}
                onChange={event => setMaterial(presets[event.target.value])}>
                {preset === "Custom" && <option disabled>Custom</option>}
                {Object.keys(presets).map(name => <option key={name}>{name}</option>)}
              </select><ChevronDown size={15} />
            </span>
          </div>
          <Section title="Optics" icon={Waves}>
            {sliders(["bend", "shoulder", "falloff", "fringe"], !optical)}
            {sliders(["radius"])}
          </Section>
          <Section title="Light & depth" icon={Sun}>
            {sliders(["angle"])}
            {sliders(["light"], !optical)}
            {sliders(["lift", "blur", "shadow"])}
            {sliders(["smoke"], solid)}
          </Section>
          <Section title="Orientation" icon={Compass} action={
            <button type="button" className="km-level" disabled={readOnly || !optical}
              onClick={() => setMaterial({ ...material, roll: 0, pitch: 0 })}>
              <RotateCcw size={13} aria-hidden="true" />Level
            </button>
          }>
            {sliders(["roll", "pitch"], !optical)}
          </Section>
        </aside>
      </main>
    </div>
  );
}
