import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
import {validateManifest, duration, layersAt, assetPath} from '../src/production/capture-contract.mjs';
import {prepare, validatePacket} from './production-render.mjs';

const asset = (id = 'a') => ({id, kind: 'checkpoint', src: 'assets/' + id + '.png', sha256: 'a'.repeat(64), width: 1920, height: 1080, durationSeconds: 0, provenance: {receiptSha256: 'b'.repeat(64), sourceRevision: 'c'.repeat(40), sceneId: 'synthetic-scene', captureKind: 'checkpoint'}});
const edit = () => ({version: 1, id: 'test-edit', width: 1920, height: 1080, fps: 30, loop: true, assets: ['a', 'b', 'c', 'd'].map(asset), shots: ['a', 'b', 'c', 'd'].map(id => ({id, assetId: id, durationFrames: 180, dissolveToNextFrames: 20, sourceStartFrame: 0}))});
function rejected(change) {const m = edit(); change(m); assert.throws(() => validateManifest(m));}
test('reference edit covers exactly 720 frames without a gap', () => {
  const m = validateManifest(edit()); assert.equal(duration(m), 720);
  for (let frame = 0; frame < 720; frame++) {
    const layers = layersAt(frame, m);
    assert.ok(layers.length >= 1 && layers.length <= 2);
    assert.equal(layers[0].opacity, 1);
    assert.ok(layers.every(l => l.opacity >= 0 && l.opacity <= 1));
  }
});
test('last decoded source selection equals first at cyclic seam', () => {
  const m = edit(), first = layersAt(0, m).at(-1), last = layersAt(719, m).at(-1);
  assert.equal(first.index, 0); assert.equal(last.index, 0); assert.equal(last.opacity, 1);
  assert.equal(layersAt(699, m).length, 1);
  assert.equal(layersAt(700, m).at(-1).opacity, 0);
});
test('source geometry, provenance and assets cannot silently degrade', () => {
  rejected(m => m.assets[0].width = 1280);
  rejected(m => m.assets[0].provenance.sourceRevision = 'unknown');
  rejected(m => m.assets = []);
  rejected(m => m.shots[0].assetId = 'missing');
});
test('only known full-frame editorial fields are accepted', () => {
  rejected(m => m.shots[0].crop = [0, 0, 1, 1]);
  rejected(m => m.assets[0].fallback = 'product-panel');
  rejected(m => m.hideProviderBanner = true);
});
test('untrusted paths and external locations are refused', () => {
  for (const p of ['../capture.png', '/capture.png', 'https://example.invalid/a.png', 'assets/../a.png', 'assets\\a.png']) assert.throws(() => assetPath(p));
});
test('invalid durations, dissolve overlap and trims fail', () => {
  rejected(m => m.shots[0].durationFrames = 1.5);
  rejected(m => m.shots[0].dissolveToNextFrames = 180);
  rejected(m => m.shots[1].durationFrames = 10);
  rejected(m => m.shots[0].sourceStartFrame = 1);
});
test('continuous media consumes incoming preroll without restarting at a cut', () => {
  const m = edit(); m.assets[1] = {...asset('b'), kind: 'recording', durationSeconds: 10, provenance: {...asset('b').provenance, captureKind: 'recording'}};
  validateManifest(m);
  const incoming = layersAt(179, m).at(-1), own = layersAt(180, m)[0];
  assert.equal(incoming.from, own.from);
  assert.equal(179 - incoming.from + 1, 180 - own.from);
  m.assets[1].durationSeconds = 6; assert.throws(() => validateManifest(m));
});
test('nonloop final dissolve is refused', () => {
  rejected(m => m.loop = false);
  const m = edit(); m.loop = false; m.shots.at(-1).dissolveToNextFrames = 0;
  validateManifest(m);
});
test('failed receipts and missing prepared assets fail before rendering', () => {
  const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../../../.scratch/capture-edit-tests');
  fs.mkdirSync(root, {recursive: true});
  const folder = fs.mkdtempSync(path.join(root, 'test-'));
  try {
    fs.writeFileSync(path.join(folder, 'receipt.json'), JSON.stringify({status: 'failed'}));
    fs.writeFileSync(path.join(folder, 'recipe.json'), JSON.stringify({version: 1, id: 'negative', width: 1920, height: 1080, fps: 30, loop: false, shots: [{id: 'a', take: 'main', checkpoint: 'a', durationFrames: 10, dissolveToNextFrames: 0}]}));
    assert.throws(() => prepare(path.join(folder, 'recipe.json'), {main: folder}, path.join(folder, 'out')));
    fs.mkdirSync(path.join(folder, 'public'));
    const m = edit(), bytes = JSON.stringify(m);
    fs.writeFileSync(path.join(folder, 'public/manifest.json'), bytes);
    assert.throws(() => validatePacket(folder));
  } finally {fs.rmSync(folder, {recursive: true});}
});
