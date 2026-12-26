import { projectLight, type Material } from "./material";

export type RenderStatus = "Loading" | "WebGL 2" | "CSS fallback";
type GL = WebGL2RenderingContext;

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
uniform vec2 size, cover, sceneOffset, tilt, lightDirection;
uniform float radius, bend, shoulder, falloff, fringe, light;

vec3 sampleScene(vec2 point) {
  vec4 texel = texture(wallpaper, 0.5 + (point + sceneOffset) / cover);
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
  float glint = 1.0 - smoothstep(0.0, 2.8, depth);
  float glow = 1.0 - smoothstep(0.0, 15.0, depth);
  return 0.01 * light * lobe * (0.56 * glint + 0.26 * glow);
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
  color = vec4(rgb * opacity + shine, opacity + shine);
}`;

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
    const texture = gl.createTexture();
    if (!texture) throw new Error("No wallpaper texture");
    gl.useProgram(program);
    gl.bindTexture(gl.TEXTURE_2D, texture);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
    gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, true);
    return { program, texture };
  } catch (error) {
    gl.deleteProgram(program);
    throw error;
  }
}

type Rect = Pick<DOMRect, "width" | "height" | "left" | "top">;

// Keep cover, origin and optical distances in CSS pixels even when backing
// pixels are rounded or capped. Account for fractional grid track boundaries.
export function opticalFrame(
  pane: Rect,
  scene: Rect,
  image: Pick<HTMLImageElement, "naturalWidth" | "naturalHeight">,
  dpr: number,
) {
  const scale = Math.max(scene.width / image.naturalWidth, scene.height / image.naturalHeight);
  const density = Math.min(2, dpr || 1);
  return {
    width: Math.round(pane.width * density),
    height: Math.round(pane.height * density),
    coverWidth: image.naturalWidth * scale,
    coverHeight: image.naturalHeight * scale,
    offsetX: pane.left - scene.left + (pane.width - scene.width) / 2,
    offsetY: pane.top - scene.top + (pane.height - scene.height) / 2,
  };
}

// A single texture belongs to a single context, never to the source image.
export function mountRenderer(
  canvas: HTMLCanvasElement,
  scene: HTMLElement,
  report: (status: RenderStatus) => void,
) {
  const gl = canvas.getContext("webgl2", { antialias: false, depth: false, alpha: true, premultipliedAlpha: true });
  const observer = typeof ResizeObserver === "function" ? new ResizeObserver(draw) : null;
  let resources: ReturnType<typeof pipeline> | undefined;
  let material: Material;
  let image: HTMLImageElement | undefined;
  let loaded = false;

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

  function draw() {
    if (!gl || !resources || !loaded || !image || !material) return;
    const pane = canvas.getBoundingClientRect();
    if (!pane.width || !pane.height) return;
    const frame = opticalFrame(pane, scene.getBoundingClientRect(), image, window.devicePixelRatio);
    if (canvas.width !== frame.width || canvas.height !== frame.height) {
      canvas.width = frame.width;
      canvas.height = frame.height;
      gl.viewport(0, 0, frame.width, frame.height);
    }
    const { program } = resources;
    gl.uniform2f(gl.getUniformLocation(program, "size"), pane.width, pane.height);
    gl.uniform2f(gl.getUniformLocation(program, "cover"), frame.coverWidth, frame.coverHeight);
    gl.uniform2f(gl.getUniformLocation(program, "sceneOffset"), frame.offsetX, frame.offsetY);
    const { tiltX, tiltY, lightX, lightY } = projectLight(material);
    gl.uniform2f(gl.getUniformLocation(program, "tilt"), tiltX, tiltY);
    gl.uniform2f(gl.getUniformLocation(program, "lightDirection"), lightX, lightY);
    for (const axis of scalarInputs) {
      gl.uniform1f(gl.getUniformLocation(program, axis), material[axis]);
    }
    gl.drawArrays(gl.TRIANGLES, 0, 3);
    report("WebGL 2");
  }

  function upload() {
    if (!gl || !resources || !image) return;
    try {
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
      console.warn("KM-01 renderer unavailable", error);
      fallback();
    }
  }
  function lost(event: Event) {
    event.preventDefault();
    loaded = false;
    fallback();
  }
  function detachImage() {
    if (image) image.onload = image.onerror = null;
  }

  initialize();
  observer?.observe(scene);
  observer?.observe(canvas);
  window.addEventListener("resize", draw);
  canvas.addEventListener("webglcontextlost", lost);
  canvas.addEventListener("webglcontextrestored", initialize);
  return {
    scene(url: string) {
      if (!gl) return;
      detachImage();
      loaded = false;
      if (resources) report("Loading");
      image = new Image();
      image.onload = upload;
      image.onerror = fallback;
      image.src = url;
    },
    update(next: Material) {
      // Smoke and shadow composite in CSS without invalidating the texture.
      if (material && opticalInputs.every(key => next[key] === material[key])) return;
      material = next;
      draw();
    },
    dispose() {
      detachImage();
      observer?.disconnect();
      window.removeEventListener("resize", draw);
      canvas.removeEventListener("webglcontextlost", lost);
      canvas.removeEventListener("webglcontextrestored", initialize);
      clear();
    },
  };
}
