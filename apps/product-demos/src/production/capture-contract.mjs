/** File boundary for genuine captures. All timing here is editorial, never app dispatch. */
const integer = (v, min, max) => {if (!Number.isSafeInteger(v) || v < min || v > max) throw new Error('Invalid integer in capture edit');};
const keys = (o, required, optional = []) => {
  if (!o || typeof o !== 'object' || Array.isArray(o)) throw new Error('Expected capture-edit object');
  if (required.some(k => !(k in o)) || Object.keys(o).some(k => ![...required, ...optional].includes(k))) throw new Error('Missing or unsupported capture-edit field');
};
const id = v => {if (typeof v !== 'string' || !/^[a-z][a-z0-9-]{0,63}$/.test(v)) throw new Error('Invalid capture ID');};
export function assetPath(v) {
  if (typeof v !== 'string' || !v || v.startsWith('/') || v.includes('\\') || !/^[a-zA-Z0-9_./-]+$/.test(v) || v.split('/').some(p => !p || p === '.' || p === '..')) throw new Error('Only contained relative asset paths are supported');
  return v;
}
export function validateManifest(m) {
  keys(m, ['version', 'id', 'width', 'height', 'fps', 'loop', 'assets', 'shots']);
  if (m.version !== 1 || typeof m.loop !== 'boolean') throw new Error('Unsupported capture edit version');
  id(m.id); integer(m.width, 640, 3840); integer(m.height, 480, 2160);
  if (![24, 25, 30, 60].includes(m.fps)) throw new Error('Unsupported editorial fps');
  if (!Array.isArray(m.assets) || !m.assets.length || m.assets.length > 128 || !Array.isArray(m.shots) || !m.shots.length || m.shots.length > 128) throw new Error('Capture assets and shots required');
  const assets = new Map(), shots = new Set();
  for (const a of m.assets) {
    keys(a, ['id', 'kind', 'src', 'sha256', 'width', 'height', 'durationSeconds', 'provenance']);
    id(a.id); assetPath(a.src);
    if (assets.has(a.id) || !['checkpoint', 'recording'].includes(a.kind) || !/^[a-f0-9]{64}$/.test(a.sha256)) throw new Error('Invalid source asset');
    if (a.width !== m.width || a.height !== m.height) throw new Error('Source geometry must equal output geometry; no crop/rescale');
    if (typeof a.durationSeconds !== 'number' || !Number.isFinite(a.durationSeconds) || a.durationSeconds < 0 || (a.kind === 'recording' && a.durationSeconds <= 0)) throw new Error('Invalid media duration');
    keys(a.provenance, ['receiptSha256', 'sourceRevision', 'sceneId', 'captureKind']);
    if (!/^[a-f0-9]{64}$/.test(a.provenance.receiptSha256) || !/^[a-f0-9]{40}$/.test(a.provenance.sourceRevision) || a.provenance.captureKind !== a.kind) throw new Error('Capture provenance required');
    assets.set(a.id, a);
  }
  for (const [i, s] of m.shots.entries()) {
    keys(s, ['id', 'assetId', 'durationFrames', 'dissolveToNextFrames', 'sourceStartFrame']);
    id(s.id);
    if (shots.has(s.id) || !assets.has(s.assetId)) throw new Error('Duplicate shot or absent source');
    shots.add(s.id); integer(s.durationFrames, 1, 36000);
    integer(s.dissolveToNextFrames, 0, s.durationFrames - 1);
    integer(s.sourceStartFrame, 0, 360000);
    if (!m.loop && i === m.shots.length - 1 && s.dissolveToNextFrames) throw new Error('Nonlooping final shot must have no outgoing dissolve');
    const incoming = i ? m.shots[i - 1].dissolveToNextFrames : m.loop ? m.shots.at(-1).dissolveToNextFrames : 0;
    if (incoming >= s.durationFrames) throw new Error('Incoming dissolve exceeds next shot duration');
    const a = assets.get(s.assetId);
    if (a.kind === 'checkpoint' && s.sourceStartFrame !== 0) throw new Error('A checkpoint has no source trim');
    if (a.kind === 'recording' && s.sourceStartFrame + incoming + s.durationFrames > Math.floor(a.durationSeconds * m.fps + .001)) throw new Error('Recording trim extends beyond retrievable frames');
  }
  if (duration(m) > 36000) throw new Error('Editorial edit exceeds bounded duration');
  return m;
}
export const duration = m => m.shots.reduce((n, s) => n + s.durationFrames, 0);
export function layersAt(frame, m) {
  integer(frame, 0, duration(m) - 1);
  let start = 0;
  for (const [i, shot] of m.shots.entries()) {
    const end = start + shot.durationFrames;
    if (frame < end) {
      const incoming = i ? m.shots[i - 1].dissolveToNextFrames : m.loop ? m.shots.at(-1).dissolveToNextFrames : 0;
      const layers = [{index: i, from: start - incoming, opacity: 1}];
      const fade = shot.dissolveToNextFrames;
      if (fade && frame >= end - fade) layers.push({index: (i + 1) % m.shots.length, from: end - fade, opacity: fade === 1 ? 1 : (frame - (end - fade)) / (fade - 1)});
      return layers;
    }
    start = end;
  }
  throw new Error('Uncovered editorial frame');
}
