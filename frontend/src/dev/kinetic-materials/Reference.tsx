import { useCallback, useLayoutEffect, useRef, useState } from "react";
import { LandingComposerGlass, resolveLandingComposerGlass } from "@/features/chat/components/LandingComposerGlass";
import RefractiveGlassCard from "@/components/ui/RefractiveGlassCard";
import { includesSurface, type SpecimenKind } from "./surfaces";
import type { Polarity, Rendering } from "./material";
import { imageRect, wallpaperStyle, type Placement, type Wallpaper } from "./wallpaper";

type Props = {
  kind: SpecimenKind;
  source: Wallpaper;
  placement: Placement;
  theme: Polarity;
  rendering: Rendering;
};

export type ReferenceView = Props & { texture: string | null };

// The original shader always applies a centered cover crop to its own window.
// Give it a viewport-shaped copy of the selected composition. The file,
// thumbnail and experimental texture continue to use the full source.
function useReferenceTexture(frame: React.RefObject<HTMLIFrameElement | null>, source: Wallpaper,
  placement: Placement, automatic: boolean) {
  const [crop, setCrop] = useState<{ image: string; placement: Placement; url: string } | null>(null);
  useLayoutEffect(() => {
    const element = frame.current;
    if (!automatic || typeof source === "string" || !element) {
      setCrop(null);
      return;
    }
    let revision = 0;
    let ticket = 0;
    let url: string | undefined;
    function clear() {
      revision++;
      cancelAnimationFrame(ticket);
      if (url) URL.revokeObjectURL(url);
      url = undefined;
    }
    const compose = () => {
      clear();
      setCrop(null);
      const id = revision;
      ticket = requestAnimationFrame(() => {
        const box = element.getBoundingClientRect();
        if (!box.width || !box.height) return;
        const scale = Math.min(2, window.devicePixelRatio || 1);
        const copy = document.createElement("canvas");
        copy.width = Math.round(box.width * scale);
        copy.height = Math.round(box.height * scale);
        const ctx = copy.getContext("2d");
        if (!ctx) return;
        const rect = imageRect(box, source, placement);
        ctx.scale(copy.width / box.width, copy.height / box.height);
        ctx.drawImage(source, rect.left, rect.top, rect.width, rect.height);
        copy.toBlob(blob => {
          if (!blob || revision !== id) return;
          url = URL.createObjectURL(blob);
          setCrop({ image: source.src, placement, url });
        });
      });
    };
    const observer = new ResizeObserver(compose);
    observer.observe(element);
    window.addEventListener("resize", compose);
    compose();
    return () => {
      observer.disconnect();
      window.removeEventListener("resize", compose);
      clear();
    };
  }, [automatic, frame, placement, source]);
  if (!automatic) return null;
  if (typeof source === "string") return source;
  // The previous render's URL can already be revoked by the time sync runs.
  return crop?.image === source.src && crop.placement === placement ? crop.url : null;
}

// Only the static entry URL is navigated. Changes are delivered directly to
// the same-origin document, never through a query, hash or network request.
export function ReferenceFrame({ kind, source, placement, theme, rendering }: Props) {
  const frame = useRef<HTMLIFrameElement>(null);
  const texture = useReferenceTexture(frame, source, placement, rendering === "Automatic");
  const sync = useCallback(() => {
    frame.current?.contentDocument?.dispatchEvent(new CustomEvent<ReferenceView>("km-reference", {
      detail: { kind, source, placement, theme, rendering, texture },
    }));
  }, [kind, source, placement, theme, rendering, texture]);
  useLayoutEffect(sync, [sync]);
  return <iframe title="Original material layer" aria-hidden="true" tabIndex={-1}
    ref={frame} src="./index.html?reference=1" onLoad={sync} />;
}

// The unmodified reference owns one texture on a dedicated canvas. Retire
// that context with its layer when the composed texture is replaced.
function OriginalLayer({ url, dock = false }: { url: string; dock?: boolean }) {
  const container = useRef<HTMLDivElement>(null);
  useLayoutEffect(() => {
    const canvas = container.current?.querySelector("canvas");
    return () => {
      const gl = canvas?.getContext("webgl2") ?? canvas?.getContext("webgl");
      if (!gl || gl.isContextLost()) return;
      gl.deleteTexture(gl.getParameter(gl.TEXTURE_BINDING_2D));
      gl.getExtension("WEBGL_lose_context")?.loseContext();
    };
  }, []);
  return (
    <div ref={container} className="absolute">
      {dock
        ? <RefractiveGlassCard wallpaperUrl={url} className="w-full h-full"
            style={{ background: "transparent", border: "none" }}
            intensity={0.006} aberration={0.006} treatment="refractive" />
        : <LandingComposerGlass wallpaperUrl={url} />}
    </div>
  );
}

export function Reference({ kind, source, placement, theme, rendering, texture }: ReferenceView) {
  const solid = rendering === "Solid";
  const original = resolveLandingComposerGlass(true, {
    treatment: solid ? "solid" : "refractive",
    wallpaperUrl: texture,
  });
  return (
    <div className="km-scene km-reference" data-theme={theme} data-kind={kind} style={wallpaperStyle(source, placement)}>
      <div className="km-assembly">
        {includesSurface(kind, "dock") && <div className="km-dock" data-solid={solid}>
          {texture && <OriginalLayer key={texture} url={texture} dock />}
        </div>}
        {includesSurface(kind, "composer") && <div className="km-pane" data-solid={solid} style={original.style}>
          {original.refractiveWallpaper && <OriginalLayer key={original.refractiveWallpaper} url={original.refractiveWallpaper} />}
        </div>}
      </div>
    </div>
  );
}
