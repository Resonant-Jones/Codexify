import {
  ChevronDown, Compass, Droplets, Moon,
  RotateCcw, SlidersHorizontal, Sun, Type, Waves, type LucideIcon,
} from "lucide-react";
import { useEffect, useMemo, useState, type CSSProperties, type ReactNode } from "react";

import { IlluminationControls, initialEnvironment, useAnalysis, useLight } from "./IlluminationControls";
import {
  balanced, controls, formatValue, presets, tints, type Axis, type Material, type Tint,
  type Polarity, type Posture, type Rendering, type View,
} from "./material";
import type { RenderStatus } from "./renderer";
import { examples, Specimen, useReducedTransparency } from "./Specimen";
import { allGlass, includesSurface, type Interaction, type SpecimenKind } from "./surfaces";
import { GlassSwitches, SpecimenPicker, StatePicker, type Workshop } from "./Surfaces.tsx";
import { useWallpaper, WallpaperControls } from "./WallpaperControls";

// A reproducible custom starting point, separate from the named lab presets.
const operator: Material = {
  tint: "Neutral / clear", tintOpacity: 8, backing: 44,
  bend: 7, shoulder: 34, falloff: 2.9, fringe: 1.3, radius: 48,
  angle: 292, light: 95, lift: 14, blur: 21, shadow: 100, roll: 0, pitch: 0,
};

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
      <span>{axis === "backing" ? "Backing" : label}</span>
      <input type="range" aria-label={label}
        aria-describedby={axis === "backing" || axis === "tintOpacity" ? "km-color-note" : undefined}
        min={min} max={max} step={step}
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
  useEffect(() => {
    const previous = document.title;
    document.title = "Kinetic Materials Lab · KM-04A";
    return () => { document.title = previous; };
  }, []);
  const [startWithOperator] = useState(() => new URLSearchParams(window.location.search).get("operator") === "1");
  const [material, setMaterial] = useState(startWithOperator ? operator : balanced);
  const [settings, setSettings] = useState(startWithOperator ?
    { ...initialEnvironment, mode: "Wallpaper" as const } : initialEnvironment);
  const [stage, setStage] = useState<HTMLDivElement | null>(null);
  const pigment = tints[material.tint];
  const wallpaper = useWallpaper();
  const [kind, setKind] = useState<SpecimenKind>(startWithOperator ? "workspace" : "composer");
  const [glass, setGlass] = useState(allGlass);
  const [interaction, setInteraction] = useState<Interaction>("Live");
  const [selected, setSelected] = useState<string[]>([]);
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
    setSettings(initialEnvironment);
    wallpaper.reset();
    setKind("composer");
    setGlass(allGlass);
    setInteraction("Live");
    setSelected([]);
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
  const { source, placement } = wallpaper;
  const reading = useAnalysis(stage, view, source, placement);
  const lamp = useLight(reading, settings, material.angle, material.light, !solid && !readOnly);
  // One transient set of lighting values feeds the existing shadow projection
  // and the shared WebGL renderer. The sliders always own the manual recipe.
  const frame = useMemo(() => lamp ? { ...material, ...lamp } : material, [lamp, material]);
  const workshop: Workshop = {
    kind, glass, interaction, selected,
    toggle(id) {
      if (interaction === "All states") return;
      setInteraction("Live");
      setSelected(old => old.includes(id) ? old.filter(item => item !== id) : [...old, id]);
    },
  };
  const specimen = { source, placement, theme, draft, material, showText, workshop, rendering: effective, report: setStatus };

  return (
    <div className="km-studio" {...wallpaper.drop}>
      {wallpaper.dragging && <div className="km-drop">Drop one wallpaper here</div>}
      <header className="km-header">
        <Mark />
        <h1>Kinetic Materials Lab</h1>
        <span className="km-id">KM–04A</span>
        <span className="km-status" role="status"><i />{label}</span>
        <button type="button" className="km-reset" onClick={reset}><RotateCcw size={15} />Reset</button>
      </header>
      <main className="km-layout">
        <section aria-label="Material preview" className="km-preview">
          <SpecimenPicker kind={kind} choose={next => {
            setKind(next);
            if (interaction === "All states" && next !== "icon" && next !== "pill") setInteraction("Live");
          }} />
          <div className="km-bar km-modes">
            <Choice label="Comparison" values={["Lab", "Compare", "Original"]} value={view} change={setView} />
            {kind !== "composer" && <StatePicker kind={kind} value={interaction} change={setInteraction} />}
            <Choice label="Sample theme" values={["Light", "Dark"]} value={theme} change={setTheme} />
          </div>
          <div className="km-stage" data-view={view} data-kind={kind} key={resetKey} ref={setStage}>
            {view !== "Lab" && <Specimen key="original" original {...specimen} />}
            {view !== "Original" && <Specimen key="lab" original={false} {...specimen} material={frame} />}
          </div>
          {kind === "workspace" && <GlassSwitches glass={glass} change={setGlass} locked={solid || readOnly} />}
          <div className="km-bar km-posture">
            <button type="button" className="km-text-toggle" aria-pressed={showText}
              onClick={() => setShowText(visible => !visible)}><Type size={16} />{kind === "composer" ? "Text" : "Content"}</button>
            {kind !== "composer" && view !== "Lab" && <span className="km-fixture-note">Representative fixture</span>}
            {showText && includesSurface(kind, "composer") && <Choice label="Text posture" values={["Idle", "Focus", "Composing"]} value={posture} change={choosePosture} />}
            {kind !== "composer" && kind !== "workspace" && view === "Lab" && <span className="km-fixture-note">
              {interaction === "Live" ? "Click a sample to select it" : "Simulated button states"}
            </span>}
          </div>
          <WallpaperControls wallpaper={wallpaper} />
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
          <IlluminationControls settings={settings} onChange={setSettings} reading={reading}
            disabled={solid || readOnly} optical={optical} applied={frame} />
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
          <div className="km-recipe">
            <span>Operator recipe · 01</span>
            <button type="button" aria-label="Load operator recipe" className="km-level"
              disabled={readOnly || material === operator} onClick={() => setMaterial(operator)}>
              {material === operator ? "Loaded" : "Load recipe"}
            </button>
          </div>
          <Section title="Glass tint" icon={Droplets} action={
            <span className="km-select km-pigment">
              <i aria-hidden="true" style={{ background: pigment ? `rgb(${pigment})` : undefined }} />
              <select aria-label="Tint character" aria-describedby="km-color-note"
                value={material.tint} disabled={readOnly || solid}
                onChange={event => setMaterial({ ...material, tint: event.target.value as Tint })}>
                {Object.keys(tints).map(name => <option key={name}>{name}</option>)}
              </select><ChevronDown size={15} aria-hidden="true" />
            </span>
          }>
            {sliders(["tintOpacity", "backing"], solid)}
            <p className="km-color-note" id="km-color-note" aria-live="polite">
              {readOnly ? "Original material settings are fixed." : solid ? "Solid surfaces override tint and backing." : <>
                {!pigment && <>Neutral stays clear at any opacity.<br /></>}
                {material.backing === 0 ? "No backing. Check text and icon contrast." :
                  "Backing adds contrast behind text and icons."}
              </>}
            </p>
          </Section>
          <Section title="Optics" icon={Waves}>
            {sliders(["bend", "shoulder", "falloff", "fringe"], !optical)}
            {sliders(["radius"])}
          </Section>
          <Section title="Light & depth" icon={Sun}>
            {sliders(["angle"], settings.mode === "Wallpaper" && !solid)}
            {sliders(["light"], !optical || settings.mode === "Wallpaper")}
            {sliders(["lift", "blur", "shadow"])}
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
