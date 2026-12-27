import { useLayoutEffect, useRef, useState, type CSSProperties } from "react";
import { Plus, RotateCcw } from "lucide-react";
import { ReferenceFrame } from "./Reference";
import { prefersReducedTransparency, onReducedTransparencyChange } from "@/theme/glassTreatment";
import { mountRenderer, type RenderStatus } from "./renderer";
import { wallpaperStyle, type Placement, type Wallpaper } from "./wallpaper";
import { castShadow, type Material, type Polarity, type Posture, type Rendering } from "./material";

export function useReducedTransparency() {
  const [reduced, setReduced] = useState(prefersReducedTransparency);
  useLayoutEffect(() => onReducedTransparencyChange(setReduced), []);
  return reduced;
}

export const examples = [
  "How does the light change along the ridge?",
  "Check the fine strokes in Il1, O0 and 8B at 16 px.",
  "A quiet place to plan the next field study.",
];

type Draft = {
  posture: Posture;
  text: string;
  setText: (text: string) => void;
};

function Content({ posture, text, setText }: Draft) {
  return (
    <div className="km-content" data-posture={posture}>
      <textarea
        value={text}
        aria-label="Sample message"
        placeholder="Write a message…"
        spellCheck={false}
        onChange={(event) => setText(event.target.value)}
      />
      <div className="km-tools">
        <button type="button" aria-label="Insert next sample" title="Insert next sample"
          onClick={() => {
            setText(examples[(examples.indexOf(text) + 1) % examples.length]);
          }}><Plus size={19} /></button>
        <span>Sample text · 16 px</span>
        <button type="button" aria-label="Clear sample" title="Clear sample" onClick={() => setText("")}>
          <RotateCcw size={16} />
        </button>
      </div>
    </div>
  );
}

type Props = {
  original: boolean;
  source: Wallpaper;
  placement: Placement;
  theme: Polarity;
  rendering: Rendering;
  draft: Draft;
  showText: boolean;
  material: Material;
  report: (status: RenderStatus) => void;
};

export function Specimen({ original, source, placement, theme, rendering, draft, showText, material, report }: Props) {
  const stage = useRef<HTMLDivElement>(null);
  const canvas = useRef<HTMLCanvasElement>(null);
  const renderer = useRef<ReturnType<typeof mountRenderer> | null>(null);
  const [status, setStatus] = useState<RenderStatus>("Loading");
  const automatic = !original && rendering === "Automatic";
  const solid = rendering === "Solid";

  useLayoutEffect(() => {
    if (!automatic || !canvas.current || !stage.current) return;
    const current = mountRenderer(canvas.current, stage.current, (state) => {
      setStatus(state);
      report(state);
    });
    renderer.current = current;
    return () => {
      current.dispose();
      renderer.current = null;
    };
  }, [automatic, report]);

  useLayoutEffect(() => renderer.current?.position(placement), [automatic, placement]);
  useLayoutEffect(() => renderer.current?.scene(source), [automatic, source]);
  useLayoutEffect(() => renderer.current?.update(material), [automatic, material]);

  const style = original ? {} : {
    "--corner": material.radius + "px",
    "--density": material.smoke / 100,
    "--shadow": castShadow(material, automatic && status === "WebGL 2"),
  } as CSSProperties;

  return (
    <section aria-label={original ? "Original composer" : "Experimental material"}
      data-theme={theme} data-render={original ? "Reference" : automatic ? status : rendering}
      className="km-scene" ref={stage} style={{ ...style, ...wallpaperStyle(source, placement) }}>
      {original && <ReferenceFrame source={source} placement={placement} theme={theme} rendering={rendering} />}
      <div className={original ? "km-pane" : "km-pane km-experiment"} data-solid={solid}>
        {automatic && <canvas aria-hidden="true" ref={canvas} style={{ visibility: status === "WebGL 2" ? "visible" : "hidden" }} />}
        {!original && !solid && <div className="km-smoke" aria-hidden="true" />}
        {showText && <Content {...draft} />}
      </div>
    </section>
  );
}
