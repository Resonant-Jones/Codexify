import type { Material } from "./material";

export type RenderStatus = "Loading" | "WebGL 2" | "CSS fallback";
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
uniform vec2 size, cover;
uniform float radius, bend, shoulder, falloff, fringe, angle, light, roll, pitch;

vec3 sampleScene(vec2 point) {
  vec4 texel = texture(wallpaper, 0.5 + point / cover);
  // Premultiplied source over the same slate as the scene, including alpha gaps.
  return texel.rgb + (1.0 - texel.a) * vec3(21., 32., 50.) / 255.0;
}

void main() {
  vec2 p = (uv - 0.5) * size;
  vec2 q = abs(p) - size * 0.5 + radius;
  float distanceIn = radius - length(max(q, 0.0)) - min(max(q.x, q.y), 0.0);
  float weight = pow(clamp(1.0 - distanceIn / shoulder, 0.0, 1.0), falloff);
  vec2 normal = normalize(p + vec2(0.0001));
  vec2 offset = normal * weight;
  vec2 sampleAt = p + weight * vec2(roll, pitch) * 0.22 + offset * bend;
  vec3 rgb = sampleScene(sampleAt);
  rgb.r = sampleScene(sampleAt + offset * fringe).r;
  rgb.b = sampleScene(sampleAt - offset * fringe).b;
  vec2 direction = vec2(cos(radians(angle)), sin(radians(angle)));
  color = vec4(rgb + weight * max(dot(normal, direction), 0.0) * light * 0.004, 1.0);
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
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR);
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

// The scene and its specimen share a center. Work in CSS pixels at every DPR.
// A single texture belongs to a single context, never to the source image.
export function mountRenderer(
  canvas: HTMLCanvasElement,
  scene: HTMLElement,
  report: (status: RenderStatus) => void,
) {
  const gl = canvas.getContext("webgl2", { antialias: false, depth: false, alpha: false });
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
    const { width, height } = canvas.getBoundingClientRect();
    if (!width || !height) return;
    const dpr = Math.min(2, window.devicePixelRatio || 1);
    const w = Math.round(width * dpr);
    const h = Math.round(height * dpr);
    if (canvas.width !== w || canvas.height !== h) {
      canvas.width = w;
      canvas.height = h;
      gl.viewport(0, 0, w, h);
    }
    const rect = scene.getBoundingClientRect();
    const scale = Math.max(rect.width / image.naturalWidth, rect.height / image.naturalHeight);
    const { program } = resources;
    gl.uniform2f(gl.getUniformLocation(program, "size"), width, height);
    gl.uniform2f(gl.getUniformLocation(program, "cover"), image.naturalWidth * scale, image.naturalHeight * scale);
    for (const axis of ["radius", "bend", "shoulder", "falloff", "fringe", "angle", "light", "roll", "pitch"] as const) {
      gl.uniform1f(gl.getUniformLocation(program, axis), material[axis]);
    }
    gl.drawArrays(gl.TRIANGLES, 0, 3);
    report("WebGL 2");
  }

  function upload() {
    if (!gl || !resources || !image) return;
    try {
      gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, image);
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
