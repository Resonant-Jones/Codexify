import type { ReactNode } from "react";
import {
  ArrowUp, BookOpen, Check, ChevronDown, Circle, Columns2, Focus, LayoutDashboard,
  MessageSquare, Minus, PanelTop, Plus, RectangleHorizontal, SquareMousePointer,
} from "lucide-react";
import { allGlass, specimens, states, type GlassMask, type Interaction, type SpecimenKind, type Surface } from "./surfaces";
import "./surfaces.css";

const tabs = {
  composer: [MessageSquare, "Composer", "Chat"],
  dock: [PanelTop, "Pill dock", "Dock"],
  icon: [Circle, "Icon button", "Icon"],
  pill: [RectangleHorizontal, "Control pill", "Pill"],
  workspace: [LayoutDashboard, "Workspace", "All"],
} as const;

export function SpecimenPicker({ kind, choose }: { kind: SpecimenKind; choose: (kind: SpecimenKind) => void }) {
  return (
    <div className="km-specimens" role="group" aria-label="Specimen">
      {(Object.keys(tabs) as SpecimenKind[]).map(key => {
        const [Icon, label, short] = tabs[key];
        return <button type="button" key={key} aria-label={specimens[key]} aria-pressed={kind === key}
          onClick={() => choose(key)}>
          <Icon size={16} aria-hidden="true" /><span>{label}</span><span>{short}</span>
        </button>;
      })}
    </div>
  );
}

export function StatePicker({ kind, value, change }: {
  kind: SpecimenKind; value: Interaction; change: (next: Interaction) => void;
}) {
  return (
    <label className="km-interaction">
      <SquareMousePointer size={15} aria-hidden="true" />State
      <span className="km-select">
        <select aria-label="Interaction state" value={value}
          onChange={event => change(event.target.value as Interaction)}>
          <option>Live</option>
          {states.map(state => <option key={state}>{state}</option>)}
          {(kind === "icon" || kind === "pill") && <option>All states</option>}
        </select><ChevronDown size={15} aria-hidden="true" />
      </span>
    </label>
  );
}

const names = { composer: "Composer", dock: "Dock", icon: "Icons", pill: "Pills" };
export function GlassSwitches({ glass, change, locked }: {
  glass: GlassMask; change: (value: GlassMask) => void; locked: boolean;
}) {
  return (
    <div className="km-switches" role="group" aria-label="Experimental glass">
      <span>Glass</span>
      {(Object.keys(allGlass) as Surface[]).map(key =>
        <label key={key}>
          <input type="checkbox" disabled={locked} checked={glass[key]} aria-label={names[key] + " glass"}
            onChange={event => change({ ...glass, [key]: event.target.checked })} />
          {names[key]}
        </label>
      )}
    </div>
  );
}

export type Workshop = {
  kind: SpecimenKind;
  glass: GlassMask;
  interaction: Interaction;
  selected: string[];
  toggle: (id: string) => void;
};

type FixtureProps = Workshop & {
  treatment: (surface: Surface) => { "data-glass": boolean; "data-solid": boolean };
  showText: boolean;
};

export function Fixtures({ kind, interaction, selected, toggle, treatment, showText }: FixtureProps) {
  function button(id: string, label: string, children: ReactNode, state: Interaction, surface?: "icon" | "pill") {
    const marked = state === "Selected" || (state === "Live" && selected.includes(id));
    const disabled = state === "Disabled";
    const Badge = disabled ? Minus : Check;
    const content = <span className="km-glyph">{children}</span>;
    return (
      <button key={id} type="button" aria-label={label} aria-pressed={marked} disabled={disabled}
        data-state={state} className={surface ? "km-hit" : "km-tab"} data-example={id}
        onClick={() => toggle(id)}>
        {surface ? <span className="km-face" data-surface={surface} {...treatment(surface)}>{content}</span> : content}
        {(marked || disabled) && <span className="km-badge"><Badge size={11} strokeWidth={3} /></span>}
      </button>
    );
  }

  if (interaction === "All states" && (kind === "icon" || kind === "pill")) {
    return (
      <div className="km-gallery" data-labels={showText}>
        {states.map(state => <div key={state}>
          {button(state, state + " sample", kind === "icon" ? <ArrowUp size={17} /> : <><Focus size={15} />Focus</>, state, kind)}
          <span>{state}</span>
        </div>)}
      </div>
    );
  }

  return (
    <>
      {(kind === "dock" || kind === "workspace") &&
        <div className="km-dock" role="group" aria-label="Sample pill dock" data-labels={showText}
          data-surface="dock" {...treatment("dock")}>
          {["Codexify", "Guardian", "Feed", "Library", "Lens"].map(name =>
            button(name, name + " sample", name, interaction === "Live" || name === "Guardian" || interaction === "Disabled"
              ? interaction : "Resting"))}
        </div>}
      {kind !== "dock" && <div className="km-actions" data-labels={showText}>
        {kind !== "pill" && button("Add", "Add sample", <Plus size={18} />, interaction, "icon")}
        {kind !== "icon" && button("Focus", "Focus sample", <><Focus size={15} />Focus</>, interaction, "pill")}
        {kind !== "icon" && button("Library pill", "Library control", <><BookOpen size={15} />Library</>, interaction, "pill")}
        {kind === "icon" && button("Split", "Split sample", <Columns2 size={16} />, interaction, "icon")}
        {kind !== "pill" && button("Send", "Send sample", <ArrowUp size={17} />, interaction, "icon")}
      </div>}
    </>
  );
}
