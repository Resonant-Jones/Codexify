import React, { useEffect, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import { Badge, BookOpen, Box, Columns2, Gauge, Heading, Layers, List, LockKeyhole, PanelTop, Ruler, Type } from "lucide-react";
import { injectCssVars } from "./theme";
import { codexifyRootCssVars } from "./theme/generated/codexifyTokens";
import { prefersReducedTransparency, resolveGlassMaterial, DEFAULT_GLASS_TREATMENT } from "./theme/glassTreatment";
import { validateUiArtifact, type NativeUiArtifact } from "./features/chat/components/generativeUi/artifactCodec";
import GenerativeUIRenderer, { isGenerativeUiEnabled } from "./features/chat/components/generativeUi/GenerativeUIRenderer";
import { OPENUI_FOUNDATION_LIBRARY_VERSION, OPENUI_FOUNDATION_COMPONENT_NAMES } from "./features/chat/components/generativeUi/openuiFoundationLibrary";
import { admitOpenUiFoundationProgram } from "./features/chat/components/generativeUi/openuiProgramAdmission";

const options = {
  Size: ["md", "sm", "lg"],
  Emphasis: ["normal", "strong", "muted"],
  Level: ["2", "3", "4"],
  Markers: ["Bullets", "Numbers"],
  Direction: ["vertical", "horizontal"],
  Wrap: ["Yes", "No"],
  Heading: ["Shown", "Hidden"],
  Tone: ["info", "neutral", "success", "warning", "danger"],
  Metric: ["Books", "Pages", "Minutes"],
  Progress: ["3", "0", "1", "2", "4", "5"],
  Status: ["Shown", "Hidden"],
} as const;
type Option = keyof typeof options;
type Settings = { [K in Option]: (typeof options)[K][number] };
type Subject = "Reading goal" | "Text" | "Heading" | "List" | "Stack" | "Card" | "Badge" | "Metric" | "Progress";
const subjects: Record<Subject, { icon: typeof Type; fields: Option[]; inputs: string; note: string }> = {
  "Reading goal": { icon: BookOpen, fields: ["Tone", "Progress", "Markers"], inputs: "All eight components in a single Stack.", note: "Check reading order and progress as the layout changes." },
  Text: { icon: Type, fields: ["Size", "Emphasis"], inputs: "text ≤ 400 · size? · emphasis?", note: "Strong emphasis uses visual weight. Check muted contrast." },
  Heading: { icon: Heading, fields: ["Level"], inputs: "text ≤ 120 · level?", note: "Uses h2, h3 or h4. Choose a level appropriate to the host outline." },
  List: { icon: List, fields: ["Markers"], inputs: "items ≤ 12 strings of 160 characters · ordered?", note: "Numbers change the markers only. The shared component still emits ul instead of ol." },
  Stack: { icon: Columns2, fields: ["Direction", "Wrap"], inputs: "direction · children ≤ 12 cards or leaves · wrap?", note: "The root is required. Check reflow and visual order at narrow widths." },
  Card: { icon: PanelTop, fields: ["Heading"], inputs: "children ≤ 8 leaves · heading? ≤ 120", note: "Optional title uses h3. A card cannot contain a stack or another card." },
  Badge: { icon: Badge, fields: ["Tone"], inputs: "text ≤ 40 · tone?", note: "Use explicit text as well as color. Contrast needs mounted review." },
  Metric: { icon: Box, fields: ["Metric"], inputs: "label ≤ 100 · value ≤ 40 · detail? ≤ 180", note: "Label and value are separate text nodes. Check reading order." },
  Progress: { icon: Gauge, fields: ["Progress", "Status"], inputs: "label ≤ 100 · 0 ≤ value ≤ max · max > 0 · statusText? ≤ 80", note: "Named progressbar with a range and percentage. Live announcements remain unverified." },
};
const widths = { Compact: 360, Intermediate: 600, Desktop: 1024 };
const component = "openui.program";
const libraryVersion = OPENUI_FOUNDATION_LIBRARY_VERSION;

// Only local selections feed these literal calls. Neither the URL nor a text editor supplies programs.
function fixture(subject: Subject, s: Settings) {
  const count = Number(s.Progress);
  const detail = count === 5 ? "Goal reached" : `${5 - count} books to go`;
  const metric = {
    Books: `CodexifyMetric("Books finished", "${count} of 5", "December")`,
    Pages: 'CodexifyMetric("Pages read", "684", "This month")',
    Minutes: 'CodexifyMetric("Reading time", "42 min", "Today")',
  }[s.Metric];
  const leaf = {
    Heading: `CodexifyHeading("December reading", "${s.Level}")`,
    Text: `CodexifyText("A little reading every evening.", "${s.Size}", "${s.Emphasis}")`,
    Badge: `CodexifyBadge("${count === 5 ? "Complete" : "Reading challenge"}", "${s.Tone}")`,
    List: `CodexifyList(["The salt garden", "A field guide to dusk", "Northbound"], ${s.Markers === "Numbers"})`,
    Metric: metric,
    Progress: `CodexifyProgress("Monthly goal", ${count}, 5${s.Status === "Shown" ? ", " + JSON.stringify(detail) : ""})`,
  };
  const card = `CodexifyCard([${leaf.Badge}, ${leaf.Text}, ${metric}, ${leaf.Progress}, ${leaf.List}]${s.Heading === "Shown" ? ', "Reading shelf"' : ""})`;
  const children = {
    ...leaf, Card: card, "Reading goal": `${leaf.Heading}, ${card}`,
    Stack: `${metric}, CodexifyMetric("Pages read this month", "684"), CodexifyMetric("Reading time today", "42 min")`,
  };
  const program = `root = CodexifyStack("${s.Direction}", [${children[subject]}], ${s.Wrap === "Yes"})`;
  return { version: 1, kind: "native", component, layout: "wide", props: { libraryVersion, program } };
}

export function inspectFixture(input: unknown): NativeUiArtifact | null {
  const artifact = validateUiArtifact(input);
  if (artifact?.kind !== "native" || artifact.component !== component || artifact.props.libraryVersion !== 2) return null;
  return admitOpenUiFoundationProgram(artifact.props).ok ? artifact : null;
}

const baselines: Record<string, string> = codexifyRootCssVars;
type Reading = { property: string; declared: string; effective: string; source: string; status: string };
function observeStyle(node: HTMLElement, property: string): Reading {
  const style = getComputedStyle(node);
  const shorthand: Record<string, string> = {
    "padding-top": "padding", "border-top-left-radius": "border-radius",
    "background-color": "background", "list-style-type": "list-style",
  };
  const source = node.style.getPropertyValue(property) || node.style.getPropertyValue(shorthand[property] ?? property);
  const token = source.match(/var\((--[\w-]+)/)?.[1];
  const effective = style.getPropertyValue(property);
  if (!token) return { property, source, declared: "—", effective, status: "Local" };
  const declared = baselines[token];
  const resolved = style.getPropertyValue(token).trim();
  const alias = declared?.match(/^var\((--[\w-]+)\)$/)?.[1];
  const base = alias ? baselines[alias] : declared;
  let status = "No baseline";
  if (!resolved) status = source.includes("var(" + token + ",") ? "Fallback" : "Unresolved";
  else if (base) {
    // Compare browser-normalized property values, including color expressions.
    const probe = document.createElement("span");
    probe.style.setProperty(property, source.replace(/var\(--[\w-]+(?:,.*)?\)/, base));
    document.body.append(probe);
    const expected = getComputedStyle(probe).getPropertyValue(property);
    probe.remove();
    status = effective && expected ? (expected === effective ? "Matches" : "Differs") : "Unavailable";
  }
  return { property, source, declared: alias ? `${declared} → ${base}` : declared ?? "—", effective, status };
}

function useMeasurements(subject: Subject, program: string, width: number) {
  const ref = useRef<HTMLDivElement>(null);
  const [report, setReport] = useState<{ rows: Reading[]; layout: string; tag: string }>();
  useEffect(() => {
    const root = ref.current;
    if (!root) return;
    const measure = () => {
      const name = subject === "Reading goal" ? "card" : subject.toLowerCase();
      const node = root.querySelector<HTMLElement>(`[data-testid="openui-foundation-${name}"]`);
      if (!node) { setReport(undefined); return; }
      const target = node.querySelector<HTMLElement>('[role="progressbar"]');
      const rows = ["padding-top", "border-top-left-radius", "gap", "background-color", "color", "font-size", "font-weight", "list-style-type"]
        .map(key => observeStyle(node, key)).filter(row => row.source);
      if (subject === "Progress" && target) rows.push(observeStyle(target, "border-top-left-radius"), observeStyle(target, "height"));
      const elements = [root, ...root.querySelectorAll<HTMLElement>("*")];
      const spills = elements.filter(el => el.clientWidth && el.scrollWidth > el.clientWidth + 1);
      const clipped = spills.some(el => ["hidden", "clip"].includes(getComputedStyle(el).overflowX));
      const stack = root.querySelector<HTMLElement>('[data-testid="openui-foundation-stack"]');
      const lines = stack && getComputedStyle(stack).flexDirection === "row"
        ? new Set(Array.from(stack.children, el => el.getBoundingClientRect().top)).size : 0;
      setReport({ rows, tag: node.tagName.toLowerCase(),
        layout: [`${root.clientWidth} px`, spills.length ? "Overflow" : "Fits", clipped ? "Clipped" : "", lines ? `${lines} row(s)` : ""].filter(Boolean).join(" · ") });
    };
    const mutations = new MutationObserver(measure);
    mutations.observe(root, { subtree: true, attributes: true, childList: true, characterData: true });
    mutations.observe(document.documentElement, { attributes: true, attributeFilter: ["style","class"] });
    const resize = typeof ResizeObserver === "undefined" ? null : new ResizeObserver(measure);
    resize?.observe(root);
    measure();
    return () => { mutations.disconnect(); resize?.disconnect(); };
  }, [subject, program, width]);
  return { ref, report };
}
const defaults = Object.fromEntries(Object.entries(options).map(([key, values]) => [key, values[0]])) as Settings;
const source = "frontend/src/features/chat/components/generativeUi/openuiFoundationLibrary.tsx";

export function Foundry() {
  const [subject, select] = useState<Subject>("Reading goal");
  const [settings, update] = useState(defaults);
  const [width, setWidth] = useState(widths.Compact);
  const [reject, setReject] = useState(false);
  const spec = subjects[subject];
  const candidate = fixture(subject, settings);
  if (reject) candidate.props.program = 'root = CodexifyText("Missing stack")';
  const artifact = inspectFixture(candidate);
  const { ref, report } = useMeasurements(subject, candidate.props.program, width);
  const material = resolveGlassMaterial(DEFAULT_GLASS_TREATMENT, { reducedTransparency: prefersReducedTransparency() });
  const choose = (name: Subject) => {
    select(name);
    update(defaults);
    setReject(false);
  };
  if (!import.meta.env.DEV || !isGenerativeUiEnabled()) {
    return <p>Preview disabled. Start development with VITE_GENERATIVE_UI=true.</p>;
  }

  return <>
    <header>
      <div className="af-brand"><Layers size={23}/>Codexify <span>/</span> Asset Foundry</div>
      <div className="af-meta"><LockKeyhole size={14}/>Read-only · Synthetic data <span className="af-mark">OpenUI v{libraryVersion}</span></div>
    </header>
    <div className="af-shell">
      <nav className="af-rail" aria-label="Specimens">
        {(Object.keys(subjects) as Subject[]).map(name => {
          const Icon = subjects[name].icon;
          return <React.Fragment key={name}>
            {name === "Reading goal" && <div className="af-caption">Composition</div>}
            {name === "Text" && <div className="af-caption">Foundation · 08</div>}
            <button aria-pressed={subject === name} onClick={() => choose(name)}><Icon size={17} aria-hidden/>{name}</button>
          </React.Fragment>;
        })}
      </nav>
      <main className="af-main">
        <div className="af-line">
          <h1>{subject}</h1>
          <div className="af-choice" role="group" aria-label="Web preview width">
            {Object.entries(widths).map(([label, px]) =>
              <button key={label} aria-pressed={width === px} onClick={() => setWidth(px)}>{label}</button>)}
          </div>
        </div>
        <div className="af-board" role="region" tabIndex={0} aria-label="Web preview, scroll horizontally for larger widths">
          <div className="af-viewport" style={{ width }}>
            <div ref={ref} className="af-stage">
              {artifact ? <GenerativeUIRenderer artifacts={[artifact]}/> :
                <p role="alert">Fixture rejected. OpenUI v2 requires a Stack root.</p>}
            </div>
          </div>
        </div>
        <div className="af-line">
          <div className="af-meta" role="status"><Ruler size={16}/>{artifact ? report?.layout ?? "Measuring…" : "No specimen mounted"}</div>
          <span className="af-meta">Web only · Scroll to inspect wider layouts</span>
        </div>
        {artifact && report && <section className="af-section">
          <div className="af-line"><h2 className="af-title">Style inspector</h2>
            <code className="af-meta">{subject === "Reading goal" ? "Card" : subject} · &lt;{report.tag}&gt;</code>
          </div>
          <table className="af-token">
            <thead><tr><th scope="col">CSS binding</th><th scope="col">Declared</th><th scope="col">Mounted</th><th scope="col">Result</th></tr></thead>
            <tbody>{report.rows.map(row =>
              <tr key={row.property}><td>{row.property}<small>{row.source}</small></td>
                <td>{row.declared}</td><td>{row.effective || "Unavailable"}</td>
                <td className={row.status === "Matches" || row.status === "Local" ? "" : "af-diff"}>{row.status}</td></tr>)}</tbody>
          </table>
          <p className="af-meta">Declared values use codexifyRootCssVars. Mounted values come from this browser. Local values belong to the component.</p>
        </section>}
      </main>
      <aside className="af-side" aria-label="Specimen inspector">
        <div className="af-line"><h2 className="af-title">Variants</h2><button className="af-mark" onClick={() => choose(subject)}>Reset</button></div>
        {spec.fields.map(key => <label key={key}>{key}
          <select value={settings[key]} onChange={event => {
            const value = options[key][event.target.selectedIndex];
            if (value !== undefined) update({ ...settings, [key]: value });
          }}>
            {options[key].map(value => <option key={value}>{value}</option>)}
          </select></label>)}
        <section className="af-section">
          <h2 className="af-caption">Foundry specimen</h2>
          <strong>{subject === "Reading goal" ? "Reading goal · 8 components" : "Codexify" + subject}</strong>
          <p>{spec.inputs}</p>
          <p>Web · openui.program v{libraryVersion} · Native v1</p>
          <p>Scout layout and accessibility parity unproven. No production qualification or agent admission.</p>
          <details><summary>Source &amp; program</summary>
            <code>{source}</code>
            {subject === "Reading goal" && <p>{OPENUI_FOUNDATION_COMPONENT_NAMES.join(", ")}</p>}
            <pre>{candidate.props.program}</pre>
          </details>
        </section>
        <section className="af-section">
          <h2 className="af-caption">Accessibility</h2>
          <p>{spec.note}</p>
          {subject !== "List" && !reject && settings.Markers === "Numbers" && <p>{subjects.List.note}</p>}
        </section>
        <section className="af-section">
          <h2 className="af-caption">Presentation</h2>
          <p>Web baseline · AppShell light, dark and material previews unavailable.</p>
          <p>Glass preference resolves to {material.effective} for the default setting. No glass applied.</p>
        </section>
        <section className="af-section">
          <h2 className="af-caption">Admission check</h2>
          <button aria-pressed={reject} onClick={() => setReject(!reject)}>{reject ? "Restore specimen" : "Try invalid root"}</button>
        </section>
      </aside>
    </div>
  </>;
}

const mount = document.getElementById("foundry");
if (import.meta.env.DEV && mount) {
  injectCssVars();
  createRoot(mount).render(<Foundry/>);
}
