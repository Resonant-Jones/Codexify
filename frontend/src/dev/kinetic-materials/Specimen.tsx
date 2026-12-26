import { useLayoutEffect, useRef, useState, type CSSProperties } from "react";
import { Plus, RotateCcw } from "lucide-react";
import { LandingComposerGlass, resolveLandingComposerGlass } from "@/features/chat/components/LandingComposerGlass";
import { prefersReducedTransparency, onReducedTransparencyChange } from "@/theme/glassTreatment";
import { mountRenderer, type RenderStatus } from "./renderer";
import { scenes, type Scene } from "./scenes";
import { castShadow, type Material, type Polarity, type Posture, type Rendering } from "./material";

export function useReducedTransparency() {
  const [reduced, setReduced] = useState(prefersReducedTransparency);
  useLayoutEffect(() => onReducedTransparencyChange(setReduced), []);
  return reduced;
}

function wallpaper(name: Scene) {
  return { backgroundImage: `url("${scenes[name]}")` };
}

// The unmodified reference samples in window coordinates. Give it its own
// centered viewport with identical cover, free of page scroll and panel offsets.
export function Reference({ params }: { params: URLSearchParams }) {
  const scene = params.get("scene") as Scene;
  const solid = useReducedTransparency() || params.get("render") === "Solid";
  const original = resolveLandingComposerGlass(true, {
    treatment: solid ? "solid" : "refractive",
    wallpaperUrl: params.get("render") === "No WebGL" ? null : scenes[scene],
  });
  return (
    <div className="km-scene km-reference" data-theme={params.get("theme")} style={wallpaper(scene)}>
      <div className="km-pane" data-solid={solid} style={original.style}>
        {original.refractiveWallpaper && <LandingComposerGlass wallpaperUrl={original.refractiveWallpaper} />}
      </div>
    </div>
  );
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
  scene: Scene;
  theme: Polarity;
  rendering: Rendering;
  draft: Draft;
  showText: boolean;
  material: Material;
  report: (status: RenderStatus) => void;
};

export function Specimen({ original, scene, theme, rendering, draft, showText, material, report }: Props) {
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

  useLayoutEffect(() => renderer.current?.scene(scenes[scene]), [automatic, scene]);
  useLayoutEffect(() => renderer.current?.update(material), [automatic, material]);

  const params = new URLSearchParams({ reference: "1", scene, theme, render: rendering });
  const style = original ? {} : {
    "--corner": material.radius + "px",
    "--density": material.smoke / 100,
    "--shadow": castShadow(material, automatic && status === "WebGL 2"),
  } as CSSProperties;

  return (
    <section aria-label={original ? "Original composer" : "Experimental material"}
      data-theme={theme} data-render={original ? "Reference" : automatic ? status : rendering}
      className="km-scene" ref={stage} style={{ ...style, ...wallpaper(scene) }}>
      {original && <iframe title="Original material layer" aria-hidden="true" tabIndex={-1}
        src={`./index.html?${params}`} />}
      <div className={original ? "km-pane" : "km-pane km-experiment"} data-solid={solid}>
        {automatic && <canvas aria-hidden="true" ref={canvas} style={{ visibility: status === "WebGL 2" ? "visible" : "hidden" }} />}
        {!original && !solid && <div className="km-smoke" aria-hidden="true" />}
        {showText && <Content {...draft} />}
      </div>
    </section>
  );
}
