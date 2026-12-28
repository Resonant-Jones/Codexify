import { createPortal } from "react-dom";
import { environmentalLight, estimateIllumination, studio, resolution } from "@/theme/illumination";
import { createContext, useEffect, useRef, useState } from "react";
import { crystalClear, crystalClearLighting, crystalClearProfile, crystalClearSurface } from "@/theme/glassTreatment";



export const AirWallpaper = createContext<string | null>(null);

// The clear center composites the native wallpaper without re-sampling it.
type GL = WebGL2RenderingContext;

const vertex = `#version 300 es
out vec2 uv;
void main() {
  vec2 corner = vec2((gl_VertexID << 1) & 2, gl_VertexID & 2);
  uv = vec2(corner.x, 1.0 - corner.y);
  gl_Position = vec4(corner * 2.0 - 1.0, 0.0, 1.0);
}`;

const fragment = `#version 300 es
precision highp float;
in vec2 uv;
out vec4 color;
uniform sampler2D wallpaper;
uniform vec2 size, cover, sceneOffset, tilt, lightDirection;
uniform vec3 highlight;
uniform float ambientEdge;
uniform float radius, bend, shoulder, falloff, fringe, light, scale;
uniform vec2 sceneSize;
uniform vec3 wash;

// The shell's 135 degree wash belongs to the wallpaper, before displacement.
// Where the image has holes, leave the underlying Air scene visible.
vec4 sampleScene(vec2 point) {
  vec2 offset = point + sceneOffset;
  vec4 texel = texture(wallpaper, 0.5 + offset / cover);
  float t = clamp(0.5 + (offset.x + offset.y) / (sceneSize.x + sceneSize.y), 0., 1.);
  vec3 rgb = mix(texel.rgb / max(texel.a, 0.0001), vec3(wash.x), mix(wash.y, wash.z, t));
  return vec4(rgb, texel.a);
}

// Nested rounded rectangles. Shrink the corner radius in proportion to the
// remaining half-height so even a shoulder wider than the radius stays round.
// A plain rounded-box SDF would give a diagonal normal seam inside that radius.
float depthAndNormal(vec2 p, out vec2 normal) {
  vec2 halfSize = size * 0.5;
  float span = min(halfSize.x, halfSize.y);
  float roundness = min(radius / span, 1.0);
  float straight = 1.0 - roundness;
  vec2 q = abs(p) - (halfSize - span);
  float extent = max(q.x, q.y);
  if (min(q.x, q.y) > straight * extent) {
    // Solve length(q - straight * extent) = roundness * extent on the arc.
    // The rationalized root also works when the quadratic term vanishes.
    float b = straight * (q.x + q.y);
    float c = dot(q, q);
    float a = 2.0 * straight * straight - roundness * roundness;
    extent = c / (b + sqrt(max(b * b - a * c, 0.0)));
  }
  vec2 outward = max(q - straight * extent, 0.0);
  normal = sign(p) * outward / max(length(outward), 0.0001);
  return max(span - extent, 0.0);
}

// Light has its own depth response. Direction selects the illuminated part
// of the perimeter. Positive y points down.
float illumination(vec2 p, vec2 normal, float depth) {
  float facing = max(dot(normal, lightDirection), 0.0);
  float tangent = dot(2.0 * p / size, vec2(-lightDirection.y, lightDirection.x));
  float lobe = pow(facing, 1.5) * exp2(-1.6 * tangent * tangent);
  float glint = 1.0 - smoothstep(0.0, max(1.0, 2.8 * scale), depth);
  float glow = 1.0 - smoothstep(0.0, 15.0 * scale, depth);
  return ambientEdge * glow + 0.01 * light * lobe * (0.56 * glint + 0.26 * glow);
}

void main() {
  vec2 p = (uv - 0.5) * size;
  vec2 normal;
  float depth = depthAndNormal(p, normal);
  float weight = pow(1.0 - smoothstep(0.0, shoulder, depth), falloff);
  // Tilt steers only the shared bend. Zero bend stays flat at any pose.
  vec2 shift = weight * bend * (normal + 0.6 * tilt);
  vec2 split = weight * normal * fringe;
  vec2 sampleAt = p + shift;
  vec4 red = sampleScene(sampleAt + split);
  vec4 green = sampleScene(sampleAt);
  vec4 blue = sampleScene(sampleAt - split);
  vec3 rgb = vec3(red.r, green.g, blue.b);

  // Fade only the subpixel handoff to the native CSS wallpaper. Clear glass
  // outputs transparent black, so no resampled copy obscures fine detail.
  float coverage = smoothstep(0.0, 0.75, max(length(shift), weight * fringe));
  float shine = illumination(p, normal, depth);
  float opacity = coverage * (1.0 - shine) * min(red.a, min(green.a, blue.a));
  float edge = length(max(abs(p) - size * 0.5 + radius, 0.0)) - radius;
  float mask = clamp(0.5 - edge / max(fwidth(edge), 0.001), 0.0, 1.0);
  color = mask * vec4(rgb * opacity + highlight * shine, opacity + shine);
}`;

function createWallpaperTexture(gl: GL) {
  const texture = gl.createTexture();
  if (!texture) throw new Error("No wallpaper texture");
  gl.bindTexture(gl.TEXTURE_2D, texture);
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_LINEAR);
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
  gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, true);
  return texture;
}

function crystalPipeline(gl: GL) {
  const program = gl.createProgram();
  if (!program) throw new Error("No shader program");
  try {
    for (const [kind, source] of [[gl.VERTEX_SHADER, vertex], [gl.FRAGMENT_SHADER, fragment]] as const) {
      const shader = gl.createShader(kind);
      if (!shader) throw new Error("No shader");
      try {
        gl.shaderSource(shader, source);
        gl.compileShader(shader);
        if (!gl.getShaderParameter(shader, gl.COMPILE_STATUS)) {
          throw new Error(gl.getShaderInfoLog(shader) ?? "Shader compilation failed");
        }
        gl.attachShader(program, shader);
      } finally {
        gl.deleteShader(shader);
      }
    }
    gl.linkProgram(program);
    if (!gl.getProgramParameter(program, gl.LINK_STATUS)) {
      throw new Error(gl.getProgramInfoLog(program) ?? "Shader link failed");
    }
    gl.useProgram(program);
    const locations = new Map<string, WebGLUniformLocation | null>();
    const uniform = (name: string) => {
      if (!locations.has(name)) locations.set(name, gl.getUniformLocation(program, name));
      return locations.get(name) ?? null;
    };
    const texture = createWallpaperTexture(gl);
    return { program, texture, uniform };
  } catch (error) {
    gl.deleteProgram(program);
    throw error;
  }
}

type Rect = Pick<DOMRect, "width" | "height" | "left" | "top">;

export function crystalClearFrame(
  pane: Rect,
  scene: Rect,
  image: Pick<HTMLImageElement, "naturalWidth" | "naturalHeight">,
) {
  const zoom = Math.max(scene.width / image.naturalWidth, scene.height / image.naturalHeight);
  return {
    coverWidth: image.naturalWidth * zoom,
    coverHeight: image.naturalHeight * zoom,
    offsetX: pane.left - scene.left + (pane.width - scene.width) / 2,
    offsetY: pane.top - scene.top + (pane.height - scene.height) / 2,
  };
}

// AppShell owns the two neutral 135° gradient stops. Read the applied wash,
// including live Depth/Fade changes, without reading any saved preferences.
function wallpaperWash(scene: HTMLElement) {
  const stops = /^linear-gradient\(135deg,\s*rgba?\(([^)]+)\),\s*rgba?\(([^)]+)\)\)/.exec(scene.style.backgroundImage);
  if (!stops) return null;
  const [r, g, b, start = 1] = stops[1].split(",").map(Number);
  const [r2, g2, b2, end = 1] = stops[2].split(",").map(Number);
  if (![g, b, r2, g2, b2].every(value => value === r)) return null;
  return [r / 255, start, end] as const;
}

type Target = { ready: (active: boolean) => void; last: number[] };
const renderers = new WeakMap<HTMLElement, ReturnType<typeof createRenderer>>();

function mountCrystalClear(output: HTMLCanvasElement, source: string, ready: Target["ready"]) {
  const scene = output.closest<HTMLElement>(".codexify-shell");
  if (!scene || typeof ResizeObserver === "undefined") return;
  let renderer = renderers.get(scene);
  if (!renderer || renderer.source !== source) {
    renderer = createRenderer(scene, source);
    if (!renderer) return;
    renderers.set(scene, renderer);
  }
  const active = renderer;
  active.add(output, ready);
  return () => {
    if (active.remove(output) && renderers.get(scene) === active) {
      renderers.delete(scene);
      scene.style.removeProperty("--air-shadow");
    }
  };
}

// Share one program and wallpaper texture across every pane in this Air shell.
function createRenderer(scene: HTMLElement, source: string) {
  const canvas = document.createElement("canvas");
  const targets = new Map<HTMLCanvasElement, Target>();
  // Air resolves private media before rendering. Never start a second
  // cross-origin fetch or copy a device wallpaper into a new object URL.
  let gl: WebGL2RenderingContext | null;
  try {
    if (!source.startsWith("data:image/") && new URL(source, document.baseURI).origin !== location.origin) return;
    gl = canvas.getContext("webgl2", { antialias: false, depth: false, alpha: true, premultipliedAlpha: true });
  } catch {
    return;
  }
  if (!gl) return;

  const image = new Image();
  let pipeline: ReturnType<typeof crystalPipeline> | undefined;
  let frame = 0;
  let aspect = 0;
  let environment = studio;
  let wash = wallpaperWash(scene);

  function release() {
    cancelAnimationFrame(frame);
    frame = 0;
    targets.forEach(target => { target.last = []; target.ready(false); });
    if (gl && pipeline) {
      gl.useProgram(null);
      gl.deleteTexture(pipeline.texture);
      gl.deleteProgram(pipeline.program);
      pipeline = undefined;
    }
  }

  function draw() {
    frame = 0;
    if (!scene || !gl || !pipeline || gl.isContextLost()) return;
    const box = scene.getBoundingClientRect();
    if (!box.width || !box.height || !wash) return;
    if (aspect !== box.width / box.height) {
      aspect = box.width / box.height;
      const sample = document.createElement("canvas");
      sample.width = sample.height = resolution;
      const ctx = sample.getContext("2d");
      const { coverWidth, coverHeight } = crystalClearFrame(box, box, image);
      try {
        if (ctx) {
          ctx.imageSmoothingQuality = "high";
          ctx.drawImage(image, (coverWidth - box.width) / 2 * image.naturalWidth / coverWidth,
            (coverHeight - box.height) / 2 * image.naturalHeight / coverHeight,
            box.width * image.naturalWidth / coverWidth, box.height * image.naturalHeight / coverHeight,
            0, 0, resolution, resolution);
          const estimate = estimateIllumination(ctx.getImageData(0, 0, resolution, resolution).data,
            { left: 0, top: 0, width: resolution, height: resolution, aspect });
          environment = environmentalLight(estimate, .35);
        }
      } catch { environment = studio; }
      scene.style.setProperty("--air-shadow", crystalClearLighting(environment.angle).cast);
    }
    for (const [output, target] of targets) {
      const pane = output.getBoundingClientRect();
      if (!pane.width || !pane.height) continue;
      const density = Math.min(2, window.devicePixelRatio || 1);
      const { coverWidth, coverHeight, offsetX, offsetY } = crystalClearFrame(pane, box, image);
      const next = [pane.width, pane.height, box.width, box.height, offsetX, offsetY, density, ...wash];
      if (next.every((value, i) => value === target.last[i])) continue;
      target.last = next;
      const width = Math.round(pane.width * density);
      const height = Math.round(pane.height * density);
      if (canvas.width !== width || canvas.height !== height) {
        canvas.width = width;
        canvas.height = height;
      }
      const { uniform } = pipeline;
      const profile = crystalClearProfile(pane.width, pane.height);
      const { tiltX, tiltY, lightX, lightY } = crystalClearLighting(environment.angle);
      gl.viewport(0, 0, width, height);
      gl.uniform2f(uniform("size"), pane.width, pane.height);
      gl.uniform2f(uniform("sceneSize"), box.width, box.height);
      gl.uniform2f(uniform("cover"), coverWidth, coverHeight);
      gl.uniform2f(uniform("sceneOffset"), offsetX, offsetY);
      gl.uniform3f(uniform("wash"), ...wash);
      gl.uniform2f(uniform("tilt"), tiltX, tiltY);
      gl.uniform2f(uniform("lightDirection"), lightX, lightY);
      gl.uniform1f(uniform("falloff"), crystalClear.falloff);
      gl.uniform1f(uniform("light"), environment.light);
      gl.uniform3f(uniform("highlight"), ...environment.highlight);
      gl.uniform1f(uniform("ambientEdge"), environment.ambientEdge);
      for (const key of ["radius", "shoulder", "bend", "fringe", "scale"] as const) {
        gl.uniform1f(uniform(key), profile[key]);
      }
      gl.drawArrays(gl.TRIANGLES, 0, 3);
      const copy = output.getContext("2d");
      if (!copy) continue;
      output.width = width;
      output.height = height;
      copy.drawImage(canvas, 0, 0);
      target.ready(true);
    }
  }

  function schedule() {
    if (pipeline && !frame) frame = requestAnimationFrame(draw);
  }

  function initialize() {
    if (!gl || gl.isContextLost() || !image.naturalWidth || pipeline) return;
    try {
      if (Math.max(image.naturalWidth, image.naturalHeight) > gl.getParameter(gl.MAX_TEXTURE_SIZE)) return;
      pipeline = crystalPipeline(gl);
      gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, image);
      gl.generateMipmap(gl.TEXTURE_2D);
      if (gl.getError() !== gl.NO_ERROR) return release();
      schedule();
    } catch {
      release();
    }
  }

  function lost(event: Event) {
    event.preventDefault();
    release();
  }

  const resize = new ResizeObserver(schedule);
  resize.observe(scene);

  const changes = new MutationObserver(() => {
    wash = wallpaperWash(scene);
    schedule();
  });
  changes.observe(scene, { subtree: true, childList: true, attributes: true, attributeFilter: ["style", "class"] });
  window.addEventListener("resize", schedule);
  scene.addEventListener("scroll", schedule, true);
  scene.addEventListener("transitionend", schedule);
  canvas.addEventListener("webglcontextlost", lost);
  canvas.addEventListener("webglcontextrestored", initialize);
  image.onload = initialize;
  image.crossOrigin = "anonymous";
  image.referrerPolicy = "no-referrer";
  image.src = source;
  function remove(output: HTMLCanvasElement) {
    resize.unobserve(output);
    targets.delete(output);
    if (targets.size) return false;
    image.onload = null;
    resize.disconnect();
    changes.disconnect();
    window.removeEventListener("resize", schedule);
    scene.removeEventListener("scroll", schedule, true);
    scene.removeEventListener("transitionend", schedule);
    canvas.removeEventListener("webglcontextlost", lost);
    canvas.removeEventListener("webglcontextrestored", initialize);
    release();
    return true;
  }
  return {
    source, remove,
    add(output: HTMLCanvasElement, ready: Target["ready"]) {
      targets.set(output, { ready, last: [] });
      resize.observe(output);
      schedule();
    },
  };
}

export function CrystalClearPane({ wallpaperUrl }: { wallpaperUrl: string }) {
  const canvas = useRef<HTMLCanvasElement>(null);
  const [ready, setReady] = useState(false);
  useEffect(() => {
    if (!canvas.current || !wallpaperUrl) return;
    setReady(false);
    return mountCrystalClear(canvas.current, wallpaperUrl, setReady);
  }, [wallpaperUrl]);

  const blur = `blur(${12 * Math.min(1, crystalClear.backing / 66)}px)`;
  return (
    <div
      className="absolute inset-0 overflow-hidden rounded-[inherit]"
      data-crystal-clear={ready ? "webgl2" : "fallback"}
      style={ready ? undefined : {
        backdropFilter: blur, WebkitBackdropFilter: blur, boxShadow: crystalClearSurface.fallbackRim,
      }}
    >
      <canvas
        ref={canvas}
        className="absolute inset-0 h-full w-full"
        style={{ visibility: ready ? "visible" : "hidden" }}
      />
      <div
        className="absolute inset-0"
        style={{
          background: crystalClearSurface.backing,
          opacity: crystalClear.backing / 100,
          maskImage: "linear-gradient(to right, transparent, black 17px, black calc(100% - 17px), transparent), linear-gradient(transparent, black 13px, black calc(100% - 13px), transparent)",
          maskComposite: "intersect",
        }}
      />
    </div>
  );
}

// Portal only decoration into existing controls. React retains their semantics,
// focus and event handlers through route and posture changes.
export function AirGlassLayers({ wallpaperUrl }: { wallpaperUrl: string }) {
  const anchor = useRef<HTMLSpanElement>(null);
  const [hosts, setHosts] = useState<HTMLElement[]>([]);
  useEffect(() => {
    const scene = anchor.current?.closest(".codexify-shell");
    if (!scene) return;
    // React can replace a button's textContent. Give the portal a dedicated
    // slot so removing its host never removes children from under React.
    const slots = new Map<HTMLElement, HTMLSpanElement>();
    const refresh = () => {
      const next = Array.from(scene.querySelectorAll<HTMLElement>(
        '.glass-pill, .codexify-dock__utility-cluster .pill-tab, [data-testid="composer-shell"] button.h-8'
      ));
      for (const [host, slot] of slots) {
        if (!next.includes(host)) {
          slot.remove();
          slots.delete(host);
        }
      }
      const layers = next.map(host => {
        const slot = slots.get(host) ?? document.createElement("span");
        if (!slot.parentElement) {
          slot.className = "air-lens";
          slot.setAttribute("aria-hidden", "true");
          host.appendChild(slot);
          slots.set(host, slot);
        }
        return slot;
      });
      setHosts(old => old.length === layers.length && old.every((slot, i) => layers[i] === slot) ? old : layers);
    };
    const observer = new MutationObserver(refresh);
    observer.observe(scene, { childList: true, subtree: true, attributes: true, attributeFilter: ["class"] });
    refresh();
    return () => {
      observer.disconnect();
      slots.forEach(slot => slot.remove());
    };
  }, []);
  return <>
    <span hidden ref={anchor} />
    {hosts.map((host, index) => createPortal(
      <CrystalClearPane wallpaperUrl={wallpaperUrl} />,
      host, String(index)
    ))}
  </>;
}
