/** Small Studio scene data contract, not a product automation protocol. */
import fs from 'node:fs';
import path from 'node:path';

function keys(value, required, optional = []) {
  if (!value || typeof value !== 'object' || Array.isArray(value)) throw new Error('Expected object');
  for (const key of required) if (!(key in value)) throw new Error('Missing field: ' + key);
  for (const key of Object.keys(value)) if (![...required, ...optional].includes(key)) throw new Error('Unknown field: ' + key);
}
function integer(value, low, high) {
  if (!Number.isSafeInteger(value) || value < low || value > high) throw new Error('Integer outside supported range');
}
function choice(value, allowed) {
  if (!allowed.includes(value)) throw new Error('Unsupported value: ' + value);
}
function slug(value) {
  if (typeof value !== 'string' || !/^[a-z][a-z0-9-]{0,63}$/.test(value)) throw new Error('Invalid stable ID');
}
export function validateFixture(fixture) {
  keys(fixture, ['version', 'project', 'thread', 'messages', 'presets']);
  if (fixture.version !== 1 || !Array.isArray(fixture.messages) || fixture.messages.length !== 3 || !Array.isArray(fixture.presets) || fixture.presets.length !== 4) throw new Error('Expected bounded synthetic fixture v1');
  for (const text of [fixture.project, fixture.thread, ...fixture.messages]) {
    if (typeof text !== 'string' || !text.trim() || text.length > 1000) throw new Error('Invalid synthetic content');
  }
  const ids = new Set();
  for (const preset of fixture.presets) {
    keys(preset, ['id', 'settings']);
    if (typeof preset.id !== 'string' || !/^[A-D]$/.test(preset.id) || ids.has(preset.id)) throw new Error('Invalid preset ID');
    ids.add(preset.id);
    const s = preset.settings;
    keys(s, ['theme_mode', 'base_color', 'background_depth', 'background_fade', 'surface_depth', 'surface_warmth', 'glass_treatment']);
    choice(s.theme_mode, ['light', 'dark']);
    choice(s.glass_treatment, ['refractive', 'frosted', 'solid']);
    if (!/^#[a-f0-9]{6}$/i.test(s.base_color)) throw new Error('Invalid accent');
    for (const key of ['background_depth', 'background_fade']) if (typeof s[key] !== 'number' || !Number.isFinite(s[key]) || s[key] < 0 || s[key] > 1) throw new Error('Invalid background treatment');
    integer(s.surface_depth, 0, 100);
    integer(s.surface_warmth, -100, 100);
  }
}
export function validateScene(scene, fixture) {
  validateFixture(fixture);
  keys(scene, ['version', 'id', 'fixture', 'capture', 'timing', 'actions', 'editorial']);
  if (scene.version !== 1) throw new Error('Unsupported scene version');
  slug(scene.id);
  if (typeof scene.fixture !== 'string') throw new Error('Fixture reference required');
  const c = scene.capture;
  keys(c, ['mode', 'viewport', 'deviceScaleFactor', 'locale', 'timezoneId', 'reducedMotion', 'colorScheme']);
  choice(c.mode, ['both', 'continuous', 'checkpoints']);
  keys(c.viewport, ['width', 'height']);
  integer(c.viewport.width, 640, 2560);
  integer(c.viewport.height, 480, 1440);
  choice(c.deviceScaleFactor, [1, 2]);
  choice(c.locale, ['en-US']);
  choice(c.timezoneId, ['UTC']);
  choice(c.reducedMotion, ['reduce', 'no-preference']);
  choice(c.colorScheme, ['light', 'dark']);
  keys(scene.timing, ['maxLatenessMs']);
  integer(scene.timing.maxLatenessMs, 0, 10000);
  if (!Array.isArray(scene.actions) || scene.actions.length < 1 || scene.actions.length > 64) throw new Error('Bounded actions required');
  const ids = new Set(), checkpoints = new Set();
  let previous = -1;
  for (const action of scene.actions) {
    choice(action.kind, ['appearance', 'workspace', 'checkpoint']);
    const extra = action.kind === 'appearance' ? ['preset', 'settleTimeoutMs', 'postSettleHoldMs'] : action.kind === 'workspace' ? ['state', 'settleTimeoutMs', 'postSettleHoldMs'] : [];
    keys(action, ['id', 'atMs', 'kind', ...extra]);
    slug(action.id);
    if (ids.has(action.id)) throw new Error('Duplicate action ID');
    ids.add(action.id);
    integer(action.atMs, 0, 120000);
    if (action.atMs < previous) throw new Error('Action times must be ordered');
    previous = action.atMs;
    if (action.kind !== 'checkpoint') {
      integer(action.settleTimeoutMs, 100, 20000);
      integer(action.postSettleHoldMs, 0, 5000);
    } else checkpoints.add(action.id);
    if (action.kind === 'appearance' && !fixture.presets.some(p => p.id === action.preset)) throw new Error('Unknown preset reference');
    if (action.kind === 'workspace') choice(action.state, ['open', 'closed']);
  }
  keys(scene.editorial, ['fps', 'shots']);
  choice(scene.editorial.fps, [24, 25, 30, 60]);
  if (!Array.isArray(scene.editorial.shots) || scene.editorial.shots.length > 64) throw new Error('Invalid editorial shots');
  for (const shot of scene.editorial.shots) {
    keys(shot, ['checkpoint', 'durationFrames'], ['dissolveToNextFrames']);
    if (!checkpoints.has(shot.checkpoint)) throw new Error('Unknown editorial checkpoint');
    if (c.mode === 'continuous') throw new Error('Continuous-only take has no checkpoint image assets');
    integer(shot.durationFrames, 1, 36000);
    if (shot.dissolveToNextFrames !== undefined) integer(shot.dissolveToNextFrames, 0, shot.durationFrames - 1);
  }
  return scene;
}
export function containedFile(file, folder) {
  const absolute = path.resolve(file), root = fs.realpathSync(folder);
  const actual = fs.realpathSync(absolute);
  if (actual !== absolute || !actual.startsWith(root + path.sep) || path.extname(actual) !== '.json') throw new Error('Input must be a contained ordinary JSON file');
  if (fs.statSync(actual).size > 256000) throw new Error('Input too large');
  return actual;
}
export function loadScene(file, studio) {
  const scenePath = containedFile(file, path.join(studio, 'scenes'));
  const scene = JSON.parse(fs.readFileSync(scenePath, 'utf8'));
  const fixturePath = containedFile(path.resolve(path.dirname(scenePath), scene.fixture), path.join(studio, 'fixtures'));
  const fixture = JSON.parse(fs.readFileSync(fixturePath, 'utf8'));
  validateScene(scene, fixture);
  return {scene, fixture, scenePath, fixturePath};
}
