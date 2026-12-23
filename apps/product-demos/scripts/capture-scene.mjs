/** Execute only the proven local appearance/Workspace seam against one owned session. */
import fs from 'node:fs';
import path from 'node:path';
import crypto from 'node:crypto';
import {createRequire} from 'node:module';
import {fileURLToPath} from 'node:url';
import {execFileSync} from 'node:child_process';
import {loadScene} from './production-scene.mjs';

const studio = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const session = fs.realpathSync(process.argv[2]);
const m = JSON.parse(fs.readFileSync(path.join(session, 'session.json')));
const {scene, fixture, scenePath, fixturePath} = loadScene(process.argv[3], studio);
const source = fs.realpathSync(m.source);
const sha = bytes => crypto.createHash('sha256').update(bytes).digest('hex');
if (m.sessionPath !== session || m.phase !== 'running' || source !== path.join(session, 'source') || m.rootHash !== sha(session)) throw new Error('Session identity mismatch');
const revision = execFileSync('git', ['rev-parse', 'HEAD'], {cwd: source, encoding: 'utf8'}).trim();
if (revision !== m.sourceRevision || execFileSync('git', ['status', '--porcelain', '--untracked-files=no'], {cwd: source, encoding: 'utf8'}).trim()) throw new Error('Pinned source changed');
for (const role of ['backend', 'ingress']) {
  const resource = m.resources.find(r => r.kind === 'container' && r.role === role);
  const obj = JSON.parse(execFileSync('docker', ['inspect', resource.id], {encoding: 'utf8'}))[0];
  if (obj.Id !== resource.id || obj.Config.Labels['codexify.showcase.session'] !== m.owner || obj.Config.Labels['codexify.showcase.root'] !== m.rootHash || !obj.State.Running) throw new Error('Runtime ownership mismatch');
  if (role === 'backend' && !obj.Mounts.some(p => p.Destination === '/app' && p.Source === source && !p.RW)) throw new Error('Source mount changed');
  if (role === 'ingress' && JSON.stringify(obj.NetworkSettings.Ports['8888/tcp']) !== JSON.stringify([{HostIp: '127.0.0.1', HostPort: String(m.ports.backend)}])) throw new Error('Ingress binding changed');
}
const settings = JSON.parse(fs.readFileSync(path.join(session, 'runtime/backend-env.json')));
if (settings.GUARDIAN_AUTH_MODE !== 'local' || settings.CODEXIFY_SINGLE_USER_ID !== 'showcase-local-s1') throw new Error('Only owned local authentication is supported');
const key = settings.GUARDIAN_API_KEY;
const secrets = [key];
const origin = 'http://127.0.0.1:' + m.ports.frontend;
const backendOrigin = 'http://127.0.0.1:' + m.ports.backend;
const require = createRequire(path.join(source, 'frontend/src/package.json'));
const {chromium, request, expect} = require('@playwright/test');
const id = 'take-' + new Date().toISOString().replaceAll(/[:.]/g, '-') + '-' + crypto.randomBytes(3).toString('hex');
const output = path.join(session, 'artifacts', id);
const input = path.join(session, 'packet', id);
const profile = path.join(session, 'runtime/browser', id);
fs.mkdirSync(output);
fs.mkdirSync(input);
fs.mkdirSync(profile, {recursive: true});
for (const [file, name] of [[scenePath, 'scene.json'], [fixturePath, 'fixture.json'], [fileURLToPath(import.meta.url), 'capture-scene.mjs'], [path.join(studio, 'scripts/production-scene.mjs'), 'production-scene.mjs']]) fs.copyFileSync(file, path.join(input, name));
const receipt = {version: 1, id, status: 'running', owner: m.owner, sourceRevision: revision,
  sceneId: scene.id, sceneSha256: sha(fs.readFileSync(scenePath)), fixtureVersion: fixture.version, fixtureSha256: sha(fs.readFileSync(fixturePath)),
  driverSha256: sha(fs.readFileSync(fileURLToPath(import.meta.url))), contractSha256: sha(fs.readFileSync(path.join(studio, 'scripts/production-scene.mjs'))),
  persistenceScope: 'device-local', capture: scene.capture, editorial: scene.editorial, editorialApplied: false,
  timingBasis: 'Requested/observed application milliseconds use a post-readiness monotonic clock. Editorial frames are independent; no exact video-frame mapping is claimed.',
  runtimeActions: [], checkpoints: [], appearanceObservations: [], pageErrors: [], blockedExternalHosts: [], navigations: [], assets: []};
const save = () => {
  let text = JSON.stringify(receipt, null, 2) + '\n';
  for (const secret of secrets) text = text.split(secret).join('[session-secret]');
  fs.writeFileSync(path.join(output, 'receipt.json'), text);
};
let context, browser, page, interrupted = false;
const onSignal = async () => {
  interrupted = true;
  await context?.close().catch(() => {});
  await browser?.close().catch(() => {});
};
process.on('SIGINT', onSignal);
process.on('SIGTERM', onSignal);
const api = await request.newContext({baseURL: backendOrigin, extraHTTPHeaders: {'X-API-Key': key}, timeout: 15000});
async function apiJson(method, url, body) {
  const response = await api.fetch(url, {method, data: body});
  const data = await response.json();
  if (url === '/api/auth/register' && response.status() === 409) return {id: settings.CODEXIFY_SINGLE_USER_ID};
  if (!response.ok()) throw new Error(method + ' ' + url + ': HTTP ' + response.status());
  return data;
}
async function snapshot() {
  return page.evaluate(async () => {
    const {accountPresentation} = await import('/features/settings/accountPresentation.ts');
    const state = accountPresentation.getSnapshot();
    const shell = document.querySelector('.codexify-shell');
    const nav = document.querySelector('[data-testid="app-shell-top-nav"]');
    const box = nav.getBoundingClientRect();
    return {document: performance.timeOrigin, route: location.pathname, epoch: state.epoch, deviceLocal: state.deviceLocal,
      ready: state.ready, saving: state.saving, error: state.error, settings: state.settings,
      accent: getComputedStyle(shell).getPropertyValue('--accent').trim(),
      surfaceDepth: getComputedStyle(shell).getPropertyValue('--surface-depth').trim(),
      surfaceWarmth: getComputedStyle(shell).getPropertyValue('--surface-warmth').trim(),
      glass: nav.getAttribute('data-glass-treatment'), nav: {x: box.x, y: box.y, width: box.width, height: box.height},
      storage: Object.fromEntries(['cfy.themeMode', 'cfy.baseColor', 'cfy.depth', 'cfy.fade', 'cfy.surfaceDepth', 'cfy.surfaceWarmth', 'cfy.glassTreatment'].map(k => [k, localStorage.getItem(k)]))};
  });
}
try {
  const password = crypto.randomBytes(24).toString('hex');
  secrets.push(password);
  await apiJson('POST', '/api/auth/register', {username: settings.CODEXIFY_SINGLE_USER_ID, password});
  const description = 'Synthetic Studio fixture; no provider dispatch.';
  const projects = await apiJson('GET', '/api/projects');
  const matches = projects.filter(p => p.name === fixture.project);
  if (matches.length > 1 || matches.some(p => p.description !== description)) throw new Error('Synthetic project name collision; existing content left unchanged');
  const project = matches[0] ?? await apiJson('POST', '/api/projects', {name: fixture.project, description});
  const projectId = Number(project.id ?? project.project?.id);
  const thread = await apiJson('POST', '/api/chat/threads', {title: fixture.thread, project_id: projectId});
  const threadId = Number(thread.id ?? thread.thread?.id);
  if (!(projectId > 0 && threadId > 0)) throw new Error('Synthetic fixture IDs unavailable');
  for (const content of fixture.messages) await apiJson('POST', '/api/chat/' + threadId + '/messages', {role: 'user', content});
  const readback = await apiJson('GET', '/api/chat/threads');
  const persisted = readback.threads.find(t => t.id === threadId);
  expect(persisted.project_id).toBe(projectId);
  receipt.fixture = {projectId, threadId, projectReused: matches.length === 1, userId: settings.CODEXIFY_SINGLE_USER_ID, messageCount: fixture.messages.length};
  if (interrupted) throw new Error('Capture interrupted before browser launch');
  const recordingRequested = performance.now();
  receipt.recordingRequestedAtUtc = new Date().toISOString();
  const recordVideo = scene.capture.mode === 'checkpoints' ? {} : {recordVideo: {dir: path.join(output, 'raw-video'), size: scene.capture.viewport}};
  context = await chromium.launchPersistentContext(profile, {headless: true, viewport: scene.capture.viewport,
    deviceScaleFactor: scene.capture.deviceScaleFactor, locale: scene.capture.locale, timezoneId: scene.capture.timezoneId,
    reducedMotion: scene.capture.reducedMotion, colorScheme: scene.capture.colorScheme, serviceWorkers: 'block', ...recordVideo});
  browser = context.browser();
  receipt.browserVersion = browser.version();
  await context.route('**/*', route => {
    const url = new URL(route.request().url());
    if (['http:', 'https:'].includes(url.protocol) && ![origin, backendOrigin].includes(url.origin)) {
      if (!receipt.blockedExternalHosts.includes(url.host)) receipt.blockedExternalHosts.push(url.host);
      return route.abort();
    }
    return route.continue();
  });
  page = context.pages()[0] ?? await context.newPage();
  page.on('pageerror', e => receipt.pageErrors.push(e.message));
  page.on('framenavigated', f => {if (f === page.mainFrame()) receipt.navigations.push({atUtc: new Date().toISOString(), route: new URL(f.url()).pathname});});
  await page.goto(origin + '/chat/' + threadId, {waitUntil: 'domcontentloaded', timeout: 45000});
  await page.getByTestId('app-shell-top-nav').waitFor({state: 'visible', timeout: 45000});
  await page.getByText(fixture.messages[0], {exact: true}).first().waitFor({state: 'visible', timeout: 45000});
  await expect.poll(() => page.evaluate(async () => {
    const {accountPresentation} = await import('/features/settings/accountPresentation.ts');
    const s = accountPresentation.getSnapshot();
    return s.ready && !s.saving && !s.error && s.deviceLocal && document.fonts.status === 'loaded';
  }), {timeout: 30000}).toBe(true);
  await page.mouse.move(scene.capture.viewport.width - 2, scene.capture.viewport.height - 2);
  await page.waitForTimeout(3200);
  const skip = page.getByRole('button', {name: 'Skip for now', exact: true});
  if (await skip.isVisible()) {
    await skip.click();
    await expect(skip).toBeHidden();
    receipt.setupActions = ['Rendered optional introduction Skip for now'];
  }
  receipt.fonts = await page.evaluate(() => ({family: getComputedStyle(document.body).fontFamily,
    faces: Array.from(document.fonts).map(f => ({family: f.family, status: f.status}))}));
  if (receipt.fonts.faces.some(f => f.status === 'error')) throw new Error('Font failed to load');
  const initial = await snapshot();
  if (!initial.deviceLocal || !initial.ready || initial.error) throw new Error('Local appearance authority unavailable');
  receipt.initial = initial;
  const navigationBaseline = receipt.navigations.length;
  const zero = performance.now();
  receipt.sceneZeroAtUtc = new Date().toISOString();
  receipt.recordingSetupToSceneZeroMs = zero - recordingRequested;
  const elapsed = () => performance.now() - zero;
  for (const action of scene.actions) {
    if (interrupted) throw new Error('Capture interrupted');
    // Browser timers can round fractional waits down. Recheck the monotonic
    // deadline so an action never dispatches before its requested time.
    while (elapsed() < action.atMs) await page.waitForTimeout(Math.max(1, Math.ceil(action.atMs - elapsed())));
    const event = {id: action.id, kind: action.kind, requestedAtMs: action.atMs, dispatchedAtMs: elapsed()};
    event.latenessMs = event.dispatchedAtMs - action.atMs;
    receipt.runtimeActions.push(event);
    save();
    if (event.latenessMs > scene.timing.maxLatenessMs) throw new Error('Application action missed lateness budget: ' + action.id);
    const before = await snapshot();
    if (before.document !== initial.document || before.epoch !== initial.epoch || !before.deviceLocal || before.error || !before.ready) throw new Error('Document or appearance authority changed');
    if (action.kind === 'appearance') {
      const preset = fixture.presets.find(p => p.id === action.preset);
      await page.evaluate(async ({settings, epoch}) => {
        const {accountPresentation} = await import('/features/settings/accountPresentation.ts');
        const s = accountPresentation.getSnapshot();
        if (s.epoch !== epoch || !s.deviceLocal || !s.ready || s.error) throw new Error('Appearance authority changed');
        accountPresentation.update(settings, epoch);
      }, {settings: preset.settings, epoch: initial.epoch});
      await expect.poll(() => page.evaluate(async settings => {
        const {accountPresentation} = await import('/features/settings/accountPresentation.ts');
        accountPresentation.refreshDeviceAppearance();
        const s = accountPresentation.getSnapshot();
        return s.ready && !s.saving && !s.error && s.deviceLocal && Object.entries(settings).every(([k, v]) => s.settings[k] === v);
      }, preset.settings), {timeout: action.settleTimeoutMs}).toBe(true);
      event.completionCondition = 'controller exact settings confirmed after device-storage reread';
      event.completionObservedAtMs = elapsed();
      await page.waitForTimeout(action.postSettleHoldMs);
      event.captureReadyAtMs = elapsed();
      const observed = await snapshot();
      expect(observed.settings).toEqual(preset.settings);
      expect(observed.accent.toLowerCase()).toBe(preset.settings.base_color.toLowerCase());
      expect(Number(observed.surfaceDepth)).toBe(preset.settings.surface_depth);
      expect(Number(observed.surfaceWarmth)).toBe(preset.settings.surface_warmth);
      expect(observed.glass).toBe(preset.settings.glass_treatment);
      observed.contentBox = await page.getByText(fixture.messages[0], {exact: true}).first().boundingBox();
      observed.workspaceOpen = await page.getByTestId('workspace-drawer-pane').count() > 0;
      receipt.appearanceObservations.push({action: action.id, preset: action.preset, ...observed});
    } else if (action.kind === 'workspace') {
      const pane = page.getByTestId('workspace-drawer-pane');
      const open = await pane.count() > 0;
      if (open !== (action.state === 'open')) await page.getByTestId('workspace-drawer-toggle').click();
      if (action.state === 'open') await pane.first().waitFor({state: 'visible', timeout: action.settleTimeoutMs});
      else await expect(pane).toHaveCount(0, {timeout: action.settleTimeoutMs});
      event.completionCondition = 'rendered Workspace pane ' + action.state;
      event.completionObservedAtMs = elapsed();
      await page.waitForTimeout(action.postSettleHoldMs);
      event.captureReadyAtMs = elapsed();
    } else {
      const observed = await snapshot();
      const image = scene.capture.mode === 'continuous' ? null : action.id + '.png';
      if (image) await page.screenshot({path: path.join(output, image)});
      receipt.checkpoints.push({id: action.id, observedAtMs: elapsed(), image, state: observed,
        workspaceOpen: await page.getByTestId('workspace-drawer-pane').count() > 0,
        providerDegradedVisible: await page.getByText('Provider degraded', {exact: true}).isVisible()});
      event.completionCondition = image ? 'actual PNG checkpoint recorded' : 'state checkpoint observed; continuous footage only';
      event.completionObservedAtMs = elapsed();
    }
    const after = await snapshot();
    expect(after.document).toBe(initial.document);
    expect(after.epoch).toBe(initial.epoch);
    expect(after.route).toBe('/chat/' + threadId);
    expect(receipt.navigations.length).toBe(navigationBaseline);
    event.completedAtMs = elapsed();
    save();
  }
  for (const item of receipt.appearanceObservations) {
    const base = receipt.appearanceObservations.find(p => p.workspaceOpen === item.workspaceOpen);
    for (const box of ['nav', 'contentBox']) for (const key of ['x', 'y', 'width', 'height']) expect(Math.abs(item[box][key] - base[box][key])).toBeLessThanOrEqual(1);
  }
  if (receipt.pageErrors.length) throw new Error('Frontend page errors occurred');
  receipt.topLevelNavigationsDuringScene = receipt.navigations.length - navigationBaseline;
  receipt.status = 'passed';
} catch (error) {
  receipt.status = interrupted ? 'interrupted' : 'failed';
  receipt.failure = String(error.stack ?? error);
  if (page) await page.screenshot({path: path.join(output, 'failure.png')}).catch(() => {});
  process.exitCode = 1;
} finally {
  await context?.close().catch(() => {});
  await browser?.close().catch(() => {});
  await api.dispose();
  process.off('SIGINT', onSignal);
  process.off('SIGTERM', onSignal);
  for (const file of fs.readdirSync(output, {recursive: true})) {
    const full = path.join(output, file);
    if (fs.statSync(full).isFile() && /\.(png|webm)$/.test(file)) receipt.assets.push({path: file, sha256: sha(fs.readFileSync(full)), bytes: fs.statSync(full).size});
  }
  save();
  console.log(JSON.stringify({status: receipt.status, output, actions: receipt.runtimeActions.length, checkpoints: receipt.checkpoints.length, failure: receipt.failure?.split('\n')[0]}));
}
