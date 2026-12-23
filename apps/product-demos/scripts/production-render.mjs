/** Local capture packet preparation and offline Remotion rendering; no hosted renderer. */
import fs from 'node:fs';
import path from 'node:path';
import crypto from 'node:crypto';
import http from 'node:http';
import https from 'node:https';
import {createRequire, syncBuiltinESMExports} from 'node:module';
import {fileURLToPath} from 'node:url';
import {execFileSync} from 'node:child_process';
import {validateManifest, assetPath, duration} from '../src/production/capture-contract.mjs';

const studio = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const repo = path.resolve(studio, '../..');
const sha = value => crypto.createHash('sha256').update(value).digest('hex');
const json = file => JSON.parse(fs.readFileSync(file, 'utf8'));
const write = (file, value) => fs.writeFileSync(file, JSON.stringify(value, null, 2) + '\n');
const keys = (o, required, optional = []) => {
  if (!o || typeof o !== 'object' || Array.isArray(o) || required.some(k => !(k in o)) || Object.keys(o).some(k => ![...required, ...optional].includes(k))) throw new Error('Invalid editorial recipe fields');
};
export function contained(file, folder) {
  const absolute = path.resolve(file), actual = fs.realpathSync(absolute), base = fs.realpathSync(folder);
  if (actual !== absolute || !actual.startsWith(base + path.sep) || !fs.statSync(actual).isFile()) throw new Error('Ordinary contained input file required');
  return actual;
}
export function probe(file) {
  const data = JSON.parse(execFileSync('ffprobe', ['-v', 'error', '-show_entries', 'format=duration:stream=codec_type,width,height,r_frame_rate,codec_name', '-of', 'json', file], {encoding: 'utf8'}));
  const video = data.streams.filter(s => s.codec_type === 'video');
  if (video.length !== 1 || data.streams.some(s => s.codec_type === 'audio')) throw new Error('One silent genuine visual stream required');
  return {width: video[0].width, height: video[0].height, durationSeconds: Number(data.format.duration) || 0, codec: video[0].codec_name, nativeFps: video[0].r_frame_rate};
}
function ignoredDestination(folder) {
  const absolute = path.resolve(folder);
  if (!absolute.startsWith(repo + path.sep) || fs.existsSync(absolute)) throw new Error('A fresh ignored output directory inside this checkout is required');
  execFileSync('git', ['check-ignore', '-q', path.relative(repo, absolute) + '/probe'], {cwd: repo});
  let parent = path.dirname(absolute);
  while (!fs.existsSync(parent)) parent = path.dirname(parent);
  if (fs.realpathSync(parent) !== parent) throw new Error('Output parent symlink refused');
  return absolute;
}
export function prepare(recipeFile, bindings, output) {
  const recipe = json(recipeFile);
  keys(recipe, ['version', 'id', 'width', 'height', 'fps', 'loop', 'shots']);
  if (recipe.version !== 1 || !Array.isArray(recipe.shots) || !recipe.shots.length) throw new Error('Editorial recipe v1 required');
  const manifest = {version: 1, id: recipe.id, width: recipe.width, height: recipe.height, fps: recipe.fps, loop: recipe.loop, assets: [], shots: []};
  const inputs = [], copies = new Map(), used = new Map();
  for (const s of recipe.shots) {
    keys(s, ['id', 'take', 'durationFrames', 'dissolveToNextFrames'], ['checkpoint', 'recording', 'sourceStartFrame']);
    if (('checkpoint' in s) === ('recording' in s)) throw new Error('Select one checkpoint or recording');
    const take = bindings[s.take];
    if (!take) throw new Error('Absent take binding: ' + s.take);
    const folder = fs.realpathSync(take);
    if (folder !== path.resolve(take)) throw new Error('Take symlink refused');
    const receiptFile = contained(path.join(folder, 'receipt.json'), folder);
    const receipt = json(receiptFile);
    if (receipt.status !== 'passed' || !receipt.capture || !Array.isArray(receipt.assets)) throw new Error('Only successful genuine scene receipts are accepted');
    const kind = 'checkpoint' in s ? 'checkpoint' : 'recording';
    let relative;
    if (kind === 'checkpoint') {
      const checkpoint = receipt.checkpoints.find(c => c.id === s.checkpoint);
      if (!checkpoint?.image) throw new Error('Checkpoint image is absent');
      relative = checkpoint.image;
    } else {
      if (!Number.isSafeInteger(s.recording) || s.recording < 0) throw new Error('Invalid recording index');
      relative = receipt.assets.filter(a => /\.webm$|\.mp4$/.test(a.path))[s.recording]?.path;
      if (!relative) throw new Error('Recording is absent');
    }
    assetPath(relative);
    const captured = receipt.assets.find(a => a.path === relative);
    if (!captured) throw new Error('Capture asset has no receipt digest');
    const file = contained(path.join(folder, relative), folder);
    const hash = sha(fs.readFileSync(file));
    if (hash !== captured.sha256) throw new Error('Capture source digest mismatch');
    const metadata = probe(file);
    if (metadata.width !== recipe.width || metadata.height !== recipe.height) throw new Error('Capture/output geometry mismatch');
    const extension = kind === 'checkpoint' ? '.png' : path.extname(relative);
    if (!['.png', '.webm', '.mp4'].includes(extension) || path.extname(relative) !== extension) throw new Error('Unsupported capture format');
    const src = 'assets/' + hash + extension;
    let assetId = used.get(src);
    if (!assetId) {
      assetId = 'capture-' + manifest.assets.length;
      used.set(src, assetId); copies.set(src, file);
      manifest.assets.push({id: assetId, kind, src, sha256: hash, width: metadata.width, height: metadata.height,
        durationSeconds: kind === 'checkpoint' ? 0 : metadata.durationSeconds,
        provenance: {receiptSha256: sha(fs.readFileSync(receiptFile)), sourceRevision: receipt.sourceRevision, sceneId: receipt.sceneId, captureKind: kind}});
      inputs.push({assetId, originalRelativePath: relative, receiptFile, metadata});
    }
    manifest.shots.push({id: s.id, assetId, durationFrames: s.durationFrames, dissolveToNextFrames: s.dissolveToNextFrames, sourceStartFrame: s.sourceStartFrame ?? 0});
  }
  validateManifest(manifest);
  const target = ignoredDestination(output);
  fs.mkdirSync(path.join(target, 'public/assets'), {recursive: true, mode: 0o700});
  fs.mkdirSync(path.join(target, 'inputs'));
  for (const [src, file] of copies) fs.copyFileSync(file, path.join(target, 'public', src), fs.constants.COPYFILE_EXCL);
  for (const [i, input] of inputs.entries()) fs.copyFileSync(input.receiptFile, path.join(target, 'inputs', 'receipt-' + i + '.json'));
  fs.copyFileSync(recipeFile, path.join(target, 'inputs/recipe.json'));
  write(path.join(target, 'public/manifest.json'), manifest);
  write(path.join(target, 'props.json'), {manifestPath: 'manifest.json'});
  write(path.join(target, 'packet.json'), {version: 1, id: recipe.id, createdAt: new Date().toISOString(),
    sourceToolingRevision: execFileSync('git', ['rev-parse', 'HEAD'], {cwd: repo, encoding: 'utf8'}).trim(),
    recipeSha256: sha(fs.readFileSync(recipeFile)), manifestSha256: sha(fs.readFileSync(path.join(target, 'public/manifest.json'))),
    inputs: inputs.map(({receiptFile, ...rest}, i) => ({...rest, receipt: 'inputs/receipt-' + i + '.json'})),
    composition: 'CodexifyPersonalizationLoop', editorialTransitions: 'full-frame linear dissolves; independent of recorded application behavior'});
  return target;
}
export function validatePacket(folder) {
  const root = fs.realpathSync(folder);
  const manifestFile = contained(path.join(root, 'public/manifest.json'), root);
  const manifest = validateManifest(json(manifestFile));
  const packet = json(contained(path.join(root, 'packet.json'), root));
  if (sha(fs.readFileSync(manifestFile)) !== packet.manifestSha256) throw new Error('Prepared manifest changed; prepare a new packet');
  if (sha(fs.readFileSync(contained(path.join(root, 'inputs/recipe.json'), root))) !== packet.recipeSha256) throw new Error('Retained editorial recipe changed');
  for (const a of manifest.assets) {
    const input = packet.inputs.find(i => i.assetId === a.id);
    if (!input) throw new Error('Source receipt reference missing');
    const receiptFile = contained(path.join(root, input.receipt), path.join(root, 'inputs'));
    const receipt = json(receiptFile);
    if (sha(fs.readFileSync(receiptFile)) !== a.provenance.receiptSha256 || receipt.status !== 'passed' || !receipt.assets.some(source => source.path === input.originalRelativePath && source.sha256 === a.sha256)) throw new Error('Retained capture provenance is unavailable or invalid');
    const file = contained(path.join(root, 'public', a.src), path.join(root, 'public'));
    if (sha(fs.readFileSync(file)) !== a.sha256) throw new Error('Prepared asset is missing or changed');
    const meta = probe(file);
    if (meta.width !== a.width || meta.height !== a.height || (a.kind === 'recording' && Math.abs(meta.durationSeconds - a.durationSeconds) > .001)) throw new Error('Prepared media metadata mismatch');
  }
  return {root, manifest};
}
export function warmBrowser(cache) {
  const sourceCache = fs.realpathSync(cache);
  process.chdir(studio);
  const require = createRequire(import.meta.url);
  const rendererRoot = path.dirname(require.resolve('@remotion/renderer/package.json'));
  const fetcher = require(path.join(rendererRoot, 'dist/browser/BrowserFetcher.js'));
  const target = path.join(studio, 'node_modules/.remotion');
  const info = fetcher.getRevisionInfo({chromeMode: 'headless-shell', version: null});
  const relative = path.relative(target, info.executablePath);
  if (relative.startsWith('..')) throw new Error('Unexpected default browser-cache layout');
  const original = contained(path.join(sourceCache, relative), sourceCache);
  const executableSha256 = sha(fs.readFileSync(original));
  if (fs.existsSync(target)) {
    if (!info.local || sha(fs.readFileSync(info.executablePath)) !== executableSha256) throw new Error('Existing browser cache differs; not overwritten');
  } else fs.cpSync(sourceCache, target, {recursive: true, force: false, errorOnExist: true, mode: fs.constants.COPYFILE_FICLONE});
  if (!fetcher.getRevisionInfo({chromeMode: 'headless-shell', version: null}).local) throw new Error('Authentic pinned browser cache is incomplete');
  return {cache: target, executableSha256};
}
function offlineBoundary() {
  const blocked = [], origins = new Set();
  const allowed = value => {
    const url = new URL(value);
    if (['data:', 'blob:', 'about:'].includes(url.protocol)) return true;
    if (['http:', 'https:'].includes(url.protocol) && ['127.0.0.1', 'localhost', '[::1]'].includes(url.hostname)) {origins.add(url.origin); return true;}
    blocked.push(url.origin); return false;
  };
  const fetch = globalThis.fetch;
  globalThis.fetch = (input, options) => {
    const url = typeof input === 'string' || input instanceof URL ? String(input) : input.url;
    if (!allowed(url)) return Promise.reject(new Error('Offline renderer refused external fetch'));
    return fetch(input, options);
  };
  for (const transport of [http, https]) {
    const request = transport.request;
    transport.request = function(input, ...rest) {
      const url = typeof input === 'string' || input instanceof URL ? String(input) : (transport === https ? 'https://' : 'http://') + (input.hostname ?? input.host ?? 'localhost') + ':' + (input.port ?? (transport === https ? 443 : 80));
      if (!allowed(url)) throw new Error('Offline renderer refused external HTTP');
      return request.call(this, input, ...rest);
    };
    transport.get = function(...args) {const req = transport.request(...args); req.end(); return req;};
  }
  const listen = http.Server.prototype.listen;
  http.Server.prototype.listen = function(first, ...args) {
    if (typeof first === 'object') return listen.call(this, {...first, host: '127.0.0.1'}, ...args);
    if (typeof first !== 'number') throw new Error('Unexpected renderer listen signature');
    if (typeof args[0] === 'string') args.shift();
    return listen.call(this, first, '127.0.0.1', ...args);
  };
  syncBuiltinESMExports();
  return {blocked, origins, allowed};
}
export async function render(folder, name = 'reference.mp4', range) {
  const {root, manifest} = validatePacket(folder);
  if (!/^[a-zA-Z0-9-]+\.mp4$/.test(name) || fs.existsSync(path.join(root, name))) throw new Error('A fresh output basename is required');
  process.chdir(studio); // Remotion's default bundled-browser cache is package-relative.
  const policy = offlineBoundary();
  const require = createRequire(import.meta.url);
  const cliRequire = createRequire(require.resolve('@remotion/cli/package.json'));
  const {bundle} = cliRequire('@remotion/bundler');
  const {openBrowser, selectComposition, renderMedia} = cliRequire('@remotion/renderer');
  const receipt = {version: 1, status: 'running', startedAt: new Date().toISOString(), composition: 'CodexifyPersonalizationLoop',
    manifestSha256: sha(fs.readFileSync(path.join(root, 'public/manifest.json'))), remotionVersion: cliRequire('remotion/package.json').version,
    width: manifest.width, height: manifest.height, fps: manifest.fps, durationInFrames: duration(manifest), range: range ?? null, externalNetwork: 'denied in Node HTTP/fetch and Chromium Fetch interception'};
  const receiptFile = path.join(root, name + '.receipt.json');
  let browser;
  try {
    const rendererRoot = path.dirname(cliRequire.resolve('@remotion/renderer/package.json'));
    const fetcher = cliRequire(path.join(rendererRoot, 'dist/browser/BrowserFetcher.js'));
    const browserInfo = fetcher.getRevisionInfo({chromeMode: 'headless-shell', version: null});
    if (!browserInfo.local) throw new Error('Pinned bundled browser cache is missing; warm the authentic Remotion cache before offline rendering');
    receipt.bundledBrowser = {version: fetcher.getExpectedVersion({version: null, chromeMode: 'headless-shell', platform: fetcher.getPlatform()}), executableSha256: sha(fs.readFileSync(browserInfo.executablePath))};
    const serveUrl = await bundle({entryPoint: path.join(studio, 'src/index.ts'), outDir: path.join(root, 'bundle-' + name),
      publicDir: path.join(root, 'public'), enableCaching: false, askAIEnabled: false, gitSource: null});
    browser = await openBrowser('chrome', {logLevel: 'error'});
    // Pinned Remotion browser API: interception is installed before a renderer
    // page is returned, before any document or source asset can be requested.
    const createPage = browser._createPageInContext.bind(browser);
    browser._createPageInContext = async options => {
      const page = await createPage(options), client = page._client();
      client.on('Fetch.requestPaused', event => {
        const method = policy.allowed(event.request.url) ? 'Fetch.continueRequest' : 'Fetch.failRequest';
        client.send(method, method === 'Fetch.continueRequest' ? {requestId: event.requestId} : {requestId: event.requestId, errorReason: 'BlockedByClient'}).catch(() => {});
      });
      await client.send('Fetch.enable', {patterns: [{urlPattern: '*'}]});
      return page;
    };
    const inputProps = {manifestPath: 'manifest.json'};
    const composition = await selectComposition({serveUrl, id: receipt.composition, inputProps, puppeteerInstance: browser, logLevel: 'error'});
    if (composition.durationInFrames !== duration(manifest) || composition.width !== manifest.width || composition.height !== manifest.height || composition.fps !== manifest.fps) throw new Error('Resolved composition metadata mismatch');
    await renderMedia({serveUrl, composition, inputProps, codec: 'h264', outputLocation: path.join(root, name),
      puppeteerInstance: browser, concurrency: 2, imageFormat: 'png', crf: 18, pixelFormat: 'yuv420p',
      overwrite: false, muted: true, logLevel: 'error', isProduction: false, ...(range ? {frameRange: range} : {})});
    if (policy.blocked.length) throw new Error('External network attempted during offline render');
    receipt.status = 'passed';
    receipt.outputSha256 = sha(fs.readFileSync(path.join(root, name)));
    receipt.outputBytes = fs.statSync(path.join(root, name)).size;
  } catch (error) {
    receipt.status = 'failed'; receipt.failure = String(error.stack ?? error); throw error;
  } finally {
    await browser?.close({silent: true});
    receipt.blockedOrigins = policy.blocked;
    receipt.requestedOrigins = [...policy.origins];
    receipt.finishedAt = new Date().toISOString();
    write(receiptFile, receipt);
  }
  return receipt;
}
function args(argv) {
  const values = {}, bindings = {};
  for (let i = 0; i < argv.length; i += 2) {
    const key = argv[i], value = argv[i + 1];
    if (!value || !key.startsWith('--')) throw new Error('Expected explicit --option value pairs');
    if (key === '--take') {
      const split = value.indexOf('='), alias = value.slice(0, split);
      if (split < 1 || !/^[a-z][a-z0-9-]*$/.test(alias) || alias in bindings) throw new Error('Unique take alias required');
      bindings[alias] = value.slice(split + 1);
    } else {if (key in values) throw new Error('Duplicate option'); values[key] = value;}
  }
  return {values, bindings};
}
if (process.argv[1] && fs.realpathSync(process.argv[1]) === fileURLToPath(import.meta.url)) {
  try {
    const command = process.argv[2], {values, bindings} = args(process.argv.slice(3));
    const allowed = command === 'warm-browser' ? ['--cache'] : command === 'prepare' ? ['--recipe', '--output'] : ['--packet', '--name', '--frames'];
    if (Object.keys(values).some(k => !allowed.includes(k))) throw new Error('Unknown production-render option');
    if (command === 'prepare') console.log(JSON.stringify({packet: prepare(values['--recipe'], bindings, values['--output'])}));
    else if (command === 'warm-browser') console.log(JSON.stringify(warmBrowser(values['--cache'])));
    else if (command === 'validate') console.log(JSON.stringify({valid: true, frames: duration(validatePacket(values['--packet']).manifest)}));
    else if (command === 'render') {
      let range;
      if (values['--frames']) {
        if (!/^\d+-\d+$/.test(values['--frames'])) throw new Error('Expected inclusive integer frame range');
        range = values['--frames'].split('-').map(Number);
        if (range[0] > range[1] || range[1] >= duration(validatePacket(values['--packet']).manifest)) throw new Error('Frame range outside production');
      }
      const receipt = await render(values['--packet'], values['--name'], range);
      console.log(JSON.stringify({status: receipt.status, sha256: receipt.outputSha256, frames: range ? range[1] - range[0] + 1 : receipt.durationInFrames}));
    } else throw new Error('Use prepare, validate or render');
  } catch (error) {console.error(String(error.stack ?? error)); process.exitCode = 1;}
}
