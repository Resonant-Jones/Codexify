import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
import {validateScene, loadScene, containedFile} from './production-scene.mjs';

const studio = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const sceneFile = path.join(studio, 'scenes/personalization-and-workspace.json');
const {scene, fixture} = loadScene(sceneFile, studio);
function invalid(change) {
  const s = structuredClone(scene), f = structuredClone(fixture);
  change(s, f);
  assert.throws(() => validateScene(s, f));
}
test('accepted example separates wall time from editorial frames', () => {
  assert.equal(validateScene(scene, fixture), scene);
  assert.equal(scene.actions[0].atMs, 0);
  assert.equal(scene.editorial.fps, 30);
});
test('unknown actions and executable instructions are refused', () => {
  invalid(s => s.actions[0].kind = 'evaluate');
  invalid(s => s.actions[0].script = 'arbitrary()');
  invalid(s => s.actions[0].url = 'https://elsewhere.invalid');
});
test('unsupported appearance claims and fields are refused', () => {
  invalid((s, f) => f.presets[0].settings.paper_tone = 20);
  invalid((s, f) => f.presets[0].settings.theme_mode = 'unshipped');
  invalid((s, f) => f.presets[0].settings.background_depth = NaN);
  invalid((s, f) => f.presets[0].settings.surface_warmth = 101);
});
test('preset and editorial asset references must resolve', () => {
  invalid(s => s.actions[0].preset = 'E');
  invalid(s => s.editorial.shots[0].checkpoint = 'absent');
});
test('action timing is ordered, bounded and integral', () => {
  invalid(s => s.actions[1].atMs = -.1);
  invalid(s => s.actions[2].atMs = 1);
  invalid(s => s.actions[0].settleTimeoutMs = 600000);
  invalid(s => s.actions[0].postSettleHoldMs = 999999);
});
test('stable IDs and legal Workspace states are required', () => {
  invalid(s => s.actions[1].id = s.actions[0].id);
  invalid(s => s.actions[2].state = 'execute');
  invalid(s => s.id = '../../outside');
});
test('editorial frames cannot become application fields', () => {
  invalid(s => s.actions[0].durationFrames = 100);
  invalid(s => s.editorial.shots[0].durationFrames = 3.5);
  invalid(s => s.editorial.shots[0].dissolveToNextFrames = 150);
});
test('capture treatment cannot hide provider status', () => {
  invalid(s => s.capture.hideProviderBanner = true);
  invalid(s => s.editorial.shots[0].mask = 'provider');
});
test('all capture modes are explicit; continuous has no still-image recipe', () => {
  const s = structuredClone(scene);
  s.capture.mode = 'checkpoints';
  assert.equal(validateScene(s, fixture), s);
  s.capture.mode = 'continuous';
  assert.throws(() => validateScene(s, fixture));
  s.editorial.shots = [];
  assert.equal(validateScene(s, fixture), s);
});
test('missing and escaping fixture files fail before browser work', () => {
  assert.throws(() => containedFile(path.join(studio, '../package.json'), path.join(studio, 'fixtures')));
  assert.throws(() => containedFile(path.join(studio, 'fixtures/not-present.json'), path.join(studio, 'fixtures')));
});
test('symlinked input cannot borrow another file authority', () => {
  const parent = path.resolve(studio, '../../.scratch/scene-contract-tests');
  fs.mkdirSync(parent, {recursive: true});
  const dir = fs.mkdtempSync(path.join(parent, 'test-'));
  try {
    fs.symlinkSync(sceneFile, path.join(dir, 'scene.json'));
    assert.throws(() => containedFile(path.join(dir, 'scene.json'), dir));
  } finally {fs.rmSync(dir, {recursive: true});}
});
