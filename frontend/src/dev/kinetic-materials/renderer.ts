import { neutral, type Light } from "./illumination";
import { projectLight, type Material } from "./material";
import { opticalProfile, type Surface } from "./surfaces";
import { centered, imageRect, type Placement, type Wallpaper } from "./wallpaper";

export type RenderStatus = "Loading" | "WebGL 2" | "CSS fallback";
type GL = WebGL2RenderingContext;
// Specimen projects the same resolved angle into its CSS shadow. Only the
// shader needs these two extra fields. Manual frames retain their old shape.
type Frame = Material & Partial<Pick<Light, "highlight" | "ambientEdge">>;

const scalarInputs = ["radius", "bend", "shoulder", "falloff", "fringe", "light"] as const;
const opticalInputs = [...scalarInputs, "angle", "roll", "pitch"] as const;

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
uniform bool contain;
uniform vec2 size, cover, sceneOffset, tilt, lightDirection;
uniform float radius, bend, shoulder, falloff, fringe, light, scale;
uniform vec3 highlight;
uniform float ambientEdge;

vec3 sampleScene(vec2 point) {
  vec2 coord = 0.5 + (point + sceneOffset) / cover;
  vec4 texel = texture(wallpaper, coord);
  // Contain exposes slate outside the image. CLAMP_TO_EDGE would smear
  // the outermost texels across the empty bars.
  if (contain && any(greaterThan(abs(coord - 0.5), vec2(0.5)))) texel = vec4(0.0);
  // Premultiplied source over the same slate as the scene, including alpha gaps.
  return texel.rgb + (1.0 - texel.a) * vec3(21., 32., 50.) / 255.0;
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
  return 0.01 * light * lobe * (0.56 * glint + 0.26 * glow) + ambientEdge * glow;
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
  vec3 rgb = vec3(sampleScene(sampleAt + split).r,
                  sampleScene(sampleAt).g,
                  sampleScene(sampleAt - split).b);

  // Fade only the subpixel handoff to the native CSS wallpaper. Clear glass
  // outputs transparent black, so no resampled copy obscures fine detail.
  float coverage = smoothstep(0.0, 0.75, max(length(shift), weight * fringe));
  float shine = illumination(p, normal, depth);
  float opacity = coverage * (1.0 - shine);
  // A shared canvas has no per-pane CSS clip. Antialias the rounded
  // outline here, including the fully circular case radius == half-height.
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

function pipeline(gl: GL) {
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

// Keep placement and optical distances in CSS pixels even when backing
// pixels are rounded or capped. Account for fractional grid track boundaries.
export function opticalFrame(
  pane: Rect,
  scene: Rect,
  image: Pick<HTMLImageElement, "naturalWidth" | "naturalHeight">,
  dpr: number,
  placement: Placement = centered,
) {
  const rect = imageRect(scene, image, placement);
  const density = Math.min(2, dpr || 1);
  return {
    width: Math.round(pane.width * density),
    height: Math.round(pane.height * density),
    coverWidth: rect.width,
    coverHeight: rect.height,
    offsetX: pane.left - scene.left + (pane.width - rect.width) / 2 - rect.left,
    offsetY: pane.top - scene.top + (pane.height - rect.height) / 2 - rect.top,
  };
}

// A single texture belongs to a single context, never to the source image.
export function mountRenderer(
  canvas: HTMLCanvasElement,
  scene: HTMLElement,
  report: (status: RenderStatus) => void,
) {
  const gl = canvas.getContext("webgl2", { antialias: false, depth: false, alpha: true, premultipliedAlpha: true });
  const observer = typeof ResizeObserver === "function" ? new ResizeObserver(measure) : null;
  let resources: ReturnType<typeof pipeline> | undefined;
  let material: Frame;
  let image: HTMLImageElement | undefined;
  let loaded = false;
  let custom = false;
  let placement = centered;

  function clear() {
    if (!resources || !gl) return;
    gl.deleteTexture(resources.texture);
    gl.deleteProgram(resources.program);
    resources = undefined;
  }

  function fallback() {
    clear();
    report("CSS fallback");
  }

  // One transparent drawing buffer bounds the entire group. Only the optical
  // rectangles are shaded. Measure on layout changes, never on a slider tick.
  let targets: HTMLElement[] = [];
  let panes: { surface: Surface; box: DOMRect; enabled: boolean }[] = [];
  let bounds: Rect | undefined;
  let sceneBox: DOMRect;
  let density = 1;

  function measure() {
    sceneBox = scene.getBoundingClientRect();
    density = Math.min(2, window.devicePixelRatio || 1);
    panes = targets.map(el => ({
      surface: el.dataset.surface as Surface,
      box: el.getBoundingClientRect(),
      enabled: el.dataset.glass === "true",
    })).filter(({ box }) => box.width > 0 && box.height > 0);
    if (!panes.length) {
      bounds = undefined;
      return;
    }
    const left = Math.min(...panes.map(pane => pane.box.left));
    const top = Math.min(...panes.map(pane => pane.box.top));
    const width = Math.max(...panes.map(pane => pane.box.right)) - left;
    const height = Math.max(...panes.map(pane => pane.box.bottom)) - top;
    bounds = { left, top, width, height };
    Object.assign(canvas.style, {
      left: left - sceneBox.left + "px", top: top - sceneBox.top + "px",
      width: width + "px", height: height + "px",
    });
    draw();
  }

  function layout() {
    const next = Array.from(scene.querySelectorAll<HTMLElement>("[data-surface]"));
    if (next.length !== targets.length || next.some((node, i) => node !== targets[i])) {
      observer?.disconnect();
      observer?.observe(scene);
      next.forEach(el => observer?.observe(el));
      targets = next;
    }
    measure();
  }

  function draw() {
    if (!gl || !resources || !loaded || !image || !material || !bounds) return;
    const width = Math.round(bounds.width * density);
    const height = Math.round(bounds.height * density);
    if (canvas.width !== width || canvas.height !== height) {
      canvas.width = width;
      canvas.height = height;
    }
    gl.clear(gl.COLOR_BUFFER_BIT);
    const { uniform } = resources;
    gl.uniform1i(uniform("contain"), placement.fit === "Contain" ? 1 : 0);
    const { tiltX, tiltY, lightX, lightY } = projectLight(material);
    gl.uniform2f(uniform("tilt"), tiltX, tiltY);
    gl.uniform2f(uniform("lightDirection"), lightX, lightY);
    gl.uniform1f(uniform("falloff"), material.falloff);
    gl.uniform1f(uniform("light"), material.light);
    gl.uniform3f(uniform("highlight"), ...(material.highlight ?? neutral));
    gl.uniform1f(uniform("ambientEdge"), material.ambientEdge ?? 0);
    for (const { surface, box, enabled } of panes) {
      if (!enabled) continue;
      const frame = opticalFrame(box, sceneBox, image, density, placement);
      const profile = opticalProfile(surface, box.width, box.height, material);
      const x = Math.round((box.left - bounds.left) * width / bounds.width);
      const y = Math.round((box.top - bounds.top) * height / bounds.height);
      gl.viewport(x, height - y - frame.height, frame.width, frame.height);
      gl.uniform2f(uniform("size"), box.width, box.height);
      gl.uniform2f(uniform("cover"), frame.coverWidth, frame.coverHeight);
      gl.uniform2f(uniform("sceneOffset"), frame.offsetX, frame.offsetY);
      for (const key of ["radius", "shoulder", "bend", "fringe", "scale"] as const) {
        gl.uniform1f(uniform(key), profile[key]);
      }
      gl.drawArrays(gl.TRIANGLES, 0, 3);
    }
    report("WebGL 2");
  }

  function upload() {
    if (!gl || !resources || !image) return;
    try {
      if (custom && Math.max(image.naturalWidth, image.naturalHeight) > gl.getParameter(gl.MAX_TEXTURE_SIZE)) {
        return fallback();
      }
      gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, image);
      gl.generateMipmap(gl.TEXTURE_2D);
      if (gl.getError() !== gl.NO_ERROR) return fallback();
      loaded = true;
      draw();
    } catch {
      fallback();
    }
  }

  function initialize() {
    if (!gl) return fallback();
    try {
      resources = pipeline(gl);
      if (image?.complete && image.naturalWidth) upload();
    } catch (error) {
      console.warn("KM-02B renderer unavailable", error);
      fallback();
    }
  }
  function lost(event: Event) {
    event.preventDefault();
    loaded = false;
    fallback();
  }
  function detachImage() {
    if (image && !custom) image.onload = image.onerror = null;
    image = undefined;
  }

  initialize();
  window.addEventListener("resize", measure);
  canvas.addEventListener("webglcontextlost", lost);
  canvas.addEventListener("webglcontextrestored", initialize);
  return {
    layout,
    scene(source: Wallpaper) {
      if (!gl) return;
      const replace = image && (custom || typeof source !== "string");
      detachImage();
      loaded = false;
      custom = typeof source !== "string";
      if (!resources && !gl.isContextLost()) initialize();
      if (resources && replace) {
        try {
          const texture = createWallpaperTexture(gl);
          gl.deleteTexture(resources.texture);
          resources.texture = texture;
        } catch {
          fallback();
        }
      }
      if (resources) report("Loading");
      if (typeof source !== "string") {
        image = source;
        upload();
        return;
      }
      image = new Image();
      image.onload = upload;
      image.onerror = fallback;
      image.src = source;
    },
    position(next: Placement) {
      if (placement === next) return;
      placement = next;
      draw();
    },
    update(next: Frame) {
      // Smoke and shadow composite in CSS without invalidating the texture.
      if (material && opticalInputs.every(key => next[key] === material[key]) &&
          (next.ambientEdge ?? 0) === (material.ambientEdge ?? 0) &&
          (next.highlight ?? neutral).every((v, i) => v === (material.highlight ?? neutral)[i])) return;
      material = next;
      draw();
    },
    dispose() {
      detachImage();
      observer?.disconnect();
      window.removeEventListener("resize", measure);
      canvas.removeEventListener("webglcontextlost", lost);
      canvas.removeEventListener("webglcontextrestored", initialize);
      clear();
    },
  };
}
