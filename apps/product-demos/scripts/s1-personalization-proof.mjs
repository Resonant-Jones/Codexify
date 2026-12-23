/** Bounded S1 proof against one owned runtime; this is not a production command surface. */
import fs from 'node:fs';
import path from 'node:path';
import crypto from 'node:crypto';
import {createRequire} from 'node:module';
import {fileURLToPath} from 'node:url';
import {execFileSync} from 'node:child_process';

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../../..');
const require = createRequire(path.join(root, 'frontend/src/package.json'));
const {chromium, request, expect} = require('@playwright/test');
const state = fs.realpathSync(process.argv[2]);
const resources = JSON.parse(fs.readFileSync(path.join(state, 'resources.json')));
if (fs.realpathSync(resources.source) !== fs.realpathSync(root)) throw new Error('Source ownership mismatch');
const sourceRevision = execFileSync('git', ['rev-parse', 'HEAD'], {cwd: root, encoding: 'utf8'}).trim();
if (sourceRevision !== resources.sourceRevision) throw new Error('Source revision mismatch');
const backend = JSON.parse(execFileSync('docker', ['inspect', resources.containers.backend], {encoding: 'utf8'}))[0];
if (backend.Id !== resources.containers.backend || backend.Config.Labels[resources.label] !== resources.owner) throw new Error('Backend ownership mismatch');
const ingress = JSON.parse(execFileSync('docker', ['inspect', resources.containers.ingress], {encoding: 'utf8'}))[0];
if (ingress.Config.Labels[resources.label] !== resources.owner) throw new Error('Ingress ownership mismatch');
const binding = ingress.NetworkSettings.Ports['8888/tcp'];
if (!binding?.some((item) => item.HostIp === '127.0.0.1' && item.HostPort === String(resources.backendPort))) throw new Error('Unexpected backend binding');
const frontendCommand = execFileSync('ps', ['-p', String(resources.frontend.pid), '-o', 'command='], {encoding: 'utf8'});
if (!frontendCommand.includes(resources.frontend.command)) throw new Error('Frontend ownership mismatch');
const origin = 'http://127.0.0.1:5179';
const backendOrigin = `http://127.0.0.1:${resources.backendPort}`;
const fixturePath = path.join(root, 'apps/product-demos/fixtures/s1-personalization.json');
const fixtureBytes = fs.readFileSync(fixturePath);
const fixture = JSON.parse(fixtureBytes);
const fields = ['theme_mode', 'base_color', 'background_depth', 'background_fade', 'surface_depth', 'surface_warmth', 'glass_treatment'];
if (fixture.version !== 1 || fixture.presets.length !== 4 || fixture.messages.length !== 3) throw new Error('Unexpected S1 fixture');
for (const preset of fixture.presets) {
  if (Object.keys(preset.settings).sort().join() !== [...fields].sort().join()) throw new Error('Preset field mismatch');
  if (!['light', 'dark'].includes(preset.settings.theme_mode) || !/^#[a-f0-9]{6}$/i.test(preset.settings.base_color)) throw new Error('Invalid theme or accent');
  if (!['refractive', 'frosted', 'solid'].includes(preset.settings.glass_treatment)) throw new Error('Invalid material');
  for (const key of ['background_depth', 'background_fade']) if (!(preset.settings[key] >= 0 && preset.settings[key] <= 1)) throw new Error('Invalid background treatment');
  for (const [key, low, high] of [['surface_depth', 0, 100], ['surface_warmth', -100, 100]]) if (!Number.isInteger(preset.settings[key]) || preset.settings[key] < low || preset.settings[key] > high) throw new Error('Invalid surface setting');
}
const attempt = new Date().toISOString().replaceAll(/[:.]/g, '-');
const output = path.join(state, 'proof-' + attempt);
fs.mkdirSync(output);
const receipt = {sourceRevision, fixtureVersion: fixture.version, fixtureSha256: crypto.createHash('sha256').update(fixtureBytes).digest('hex'), owner: resources.owner, origin, viewport: {width: 1920, height: 1080}, deviceScaleFactor: 1, locale: 'en-US', timezoneId: 'UTC', observations: [], runtimeActions: [], editorialTransitions: [], blockedExternalHosts: [], pageErrors: [], topLevelNavigations: []};
const save = () => fs.writeFileSync(path.join(output, 'receipt.json'), JSON.stringify(receipt, null, 2) + '\n');
receipt.proofDriverSha256 = crypto.createHash('sha256').update(fs.readFileSync(fileURLToPath(import.meta.url))).digest('hex');
receipt.captureProfile = resources.captureProfile;
const api = await request.newContext({baseURL: backendOrigin});
let browser, context, page;
const secretValues = [];
const localSettings = JSON.parse(fs.readFileSync(path.join(state, 'backend-env.json')));
if (localSettings.GUARDIAN_AUTH_MODE !== 'local' || localSettings.CODEXIFY_SINGLE_USER_ID !== 'showcase-local-s1') throw new Error('Expected owned local authentication mode');
const localKey = localSettings.GUARDIAN_API_KEY;
secretValues.push(localKey);
receipt.persistenceScope = 'device-local';
const apiJson = async (method, url, body) => {
  const response = await api.fetch(url, {method, data: body, headers: {'X-API-Key': localKey}});
  const data = await response.json();
  if (url === '/api/auth/register' && response.status() === 409) return {id: localSettings.CODEXIFY_SINGLE_USER_ID};
  if (!response.ok()) throw new Error(`${method} ${url}: ${response.status()}: ${JSON.stringify(data.detail).slice(0, 300)}`);
  return data;
};
try {
  const username = localSettings.CODEXIFY_SINGLE_USER_ID;
  const password = crypto.randomBytes(24).toString('hex');
  secretValues.push(password);
  const registered = await apiJson('POST', '/api/auth/register', {username, password});
  const createdProject = await apiJson('POST', '/api/projects', {name: fixture.project, description: 'Synthetic S1 presentation fixture; no provider dispatch.'});
  const projectId = Number(createdProject.id ?? createdProject.project?.id);
  if (!(projectId > 0)) throw new Error('Project ID unavailable');
  const createdThread = await apiJson('POST', '/api/chat/threads', {title: fixture.thread, project_id: projectId});
  const threadId = Number(createdThread.id ?? createdThread.thread?.id);
  if (!(threadId > 0)) throw new Error('Thread ID unavailable');
  for (const content of fixture.messages) await apiJson('POST', `/api/chat/${threadId}/messages`, {role: 'user', content});
  receipt.fixture = {projectId, threadId, accountId: registered.id ?? username, messageCount: fixture.messages.length};
  browser = await chromium.launch({headless: true});
  receipt.browserVersion = browser.version();
  context = await browser.newContext({viewport: receipt.viewport, deviceScaleFactor: 1, locale: 'en-US', timezoneId: 'UTC', reducedMotion: 'reduce', colorScheme: 'dark', serviceWorkers: 'block', recordVideo: {dir: path.join(output, 'raw-video'), size: receipt.viewport}});
  await context.route('**/*', (route) => {
    const url = new URL(route.request().url());
    if (['http:', 'https:'].includes(url.protocol) && ![origin, backendOrigin].includes(url.origin)) {
      if (!receipt.blockedExternalHosts.includes(url.host)) receipt.blockedExternalHosts.push(url.host);
      return route.abort();
    }
    return route.continue();
  });
  page = await context.newPage();
  page.on('pageerror', (error) => receipt.pageErrors.push(error.message));
  page.on('framenavigated', (frame) => { if (frame === page.mainFrame()) receipt.topLevelNavigations.push({time: Date.now(), path: new URL(frame.url()).pathname}); });
  await page.goto(origin + `/chat/${threadId}`, {waitUntil: 'domcontentloaded'});
  await page.getByTestId('app-shell-top-nav').waitFor({state: 'visible', timeout: 45000});
  await page.getByText(fixture.messages[0], {exact: true}).first().waitFor({state: 'visible', timeout: 45000});
  await expect.poll(() => page.evaluate(async () => {
    const {accountPresentation} = await import('/features/settings/accountPresentation.ts');
    const s = accountPresentation.getSnapshot();
    return s.ready && !s.saving && !s.error && s.deviceLocal;
  }), {timeout: 30000}).toBe(true);
  await page.evaluate(() => document.fonts.ready);
  await page.mouse.move(1918, 1078);
  await page.waitForTimeout(3200);
  const skipIntroduction = page.getByRole('button', {name: 'Skip for now', exact: true});
  if (await skipIntroduction.isVisible()) {
    await skipIntroduction.click();
    await expect(skipIntroduction).toBeHidden();
    receipt.runtimeActions.push({kind: 'rendered optional introduction skip', observedAt: Date.now()});
  }
  const initial = await page.evaluate(async () => {
    const {accountPresentation, presentationWorkspaceId} = await import('/features/settings/accountPresentation.ts');
    return {document: performance.timeOrigin, epoch: accountPresentation.getSnapshot().epoch, workspaceId: presentationWorkspaceId(), reducedTransparency: matchMedia('(prefers-reduced-transparency: reduce)').matches};
  });
  receipt.initial = initial;
  const navigationBaseline = receipt.topLevelNavigations.length;
  for (const [index, preset] of [...fixture.presets, fixture.presets[0]].entries()) {
    const started = Date.now();
    await page.evaluate(async ({settings, epoch}) => {
      const {accountPresentation} = await import('/features/settings/accountPresentation.ts');
      const state = accountPresentation.getSnapshot();
      if (state.epoch !== epoch || !state.ready || state.error || !state.deviceLocal) throw new Error('Local presentation authority changed or is not ready');
      accountPresentation.update(settings, epoch);
    }, {settings: preset.settings, epoch: initial.epoch});
    await expect.poll(() => page.evaluate(async (settings) => {
      const {accountPresentation} = await import('/features/settings/accountPresentation.ts');
      const s = accountPresentation.getSnapshot();
      return s.ready && !s.saving && !s.error && Object.entries(settings).every(([key, value]) => s.settings[key] === value);
    }, preset.settings), {timeout: 20000}).toBe(true);
    const confirmed = await page.evaluate(async () => {
      const {accountPresentation} = await import('/features/settings/accountPresentation.ts');
      accountPresentation.refreshDeviceAppearance();
      const state = accountPresentation.getSnapshot();
      return {settings: state.settings, deviceLocal: state.deviceLocal, storage: Object.fromEntries(['cfy.themeMode', 'cfy.baseColor', 'cfy.depth', 'cfy.fade', 'cfy.surfaceDepth', 'cfy.surfaceWarmth', 'cfy.glassTreatment'].map((key) => [key, localStorage.getItem(key)]))};
    });
    expect(confirmed.deviceLocal).toBe(true);
    expect(confirmed.settings).toEqual(preset.settings);
    await page.getByTestId('app-shell-top-nav').getAttribute('data-glass-treatment').then((value) => expect(value).toBe(preset.settings.glass_treatment));
    await page.waitForTimeout(900);
    const observed = await page.evaluate(async () => {
      const {accountPresentation} = await import('/features/settings/accountPresentation.ts');
      const shell = document.querySelector('.codexify-shell');
      const nav = document.querySelector('[data-testid="app-shell-top-nav"]');
      const box = nav.getBoundingClientRect();
      const state = accountPresentation.getSnapshot();
      return {document: performance.timeOrigin, path: location.pathname, epoch: state.epoch, deviceLocal: state.deviceLocal, ready: state.ready, saving: state.saving, error: state.error, settings: state.settings, accent: getComputedStyle(shell).getPropertyValue('--accent').trim(), surfaceDepth: getComputedStyle(shell).getPropertyValue('--surface-depth').trim(), surfaceWarmth: getComputedStyle(shell).getPropertyValue('--surface-warmth').trim(), glass: nav.getAttribute('data-glass-treatment'), nav: {x: box.x, y: box.y, width: box.width, height: box.height}};
    });
    expect(observed.document).toBe(initial.document);
    expect(observed.epoch).toBe(initial.epoch);
    expect(observed.path).toBe(`/chat/${threadId}`);
    expect(observed.accent.toLowerCase()).toBe(preset.settings.base_color.toLowerCase());
    expect(Number(observed.surfaceDepth)).toBe(preset.settings.surface_depth);
    expect(Number(observed.surfaceWarmth)).toBe(preset.settings.surface_warmth);
    expect(receipt.topLevelNavigations.length).toBe(navigationBaseline);
    const contentBox = await page.getByText(fixture.messages[0], {exact: true}).first().boundingBox();
    const screenshot = `${index}-${preset.id}.png`;
    await page.screenshot({path: path.join(output, screenshot)});
    receipt.observations.push({preset: preset.id, started, settled: Date.now(), ...observed, contentBox, deviceStorage: confirmed.storage, screenshot, sha256: crypto.createHash('sha256').update(fs.readFileSync(path.join(output, screenshot))).digest('hex')});
    receipt.runtimeActions.push({kind: 'existing appearance controller update', preset: preset.id, requestedAt: started, confirmedAt: Date.now()});
    save();
  }
  for (const item of receipt.observations) {
    for (const key of ['x', 'y', 'width', 'height']) expect(Math.abs(item.nav[key] - receipt.observations[0].nav[key])).toBeLessThanOrEqual(1);
    for (const key of ['x', 'y', 'width', 'height']) expect(Math.abs(item.contentBox[key] - receipt.observations[0].contentBox[key])).toBeLessThanOrEqual(1);
  }
  await page.getByTestId('workspace-drawer-toggle').click();
  await page.getByTestId('workspace-drawer-pane').first().waitFor({state: 'visible'});
  await page.screenshot({path: path.join(output, 'workspace-open.png')});
  receipt.runtimeActions.push({kind: 'rendered workspace button click', result: 'workspace pane visible', observedAt: Date.now()});
  await page.getByTestId('workspace-drawer-toggle').click();
  await expect(page.getByTestId('workspace-drawer-pane')).toHaveCount(0);
  expect(await page.evaluate(() => performance.timeOrigin)).toBe(initial.document);
  receipt.runtimeActions.push({kind: 'rendered workspace button click', result: 'workspace pane closed', observedAt: Date.now()});
  receipt.status = 'passed';
  receipt.topLevelNavigationsDuringAppearanceSequence = 0;
} catch (error) {
  receipt.status = 'failed';
  receipt.failure = String(error.stack ?? error);
  for (const secret of secretValues) receipt.failure = receipt.failure.split(secret).join('[session-secret]');
  if (page) await page.screenshot({path: path.join(output, 'failure.png')}).catch(() => {});
  process.exitCode = 1;
} finally {
  await context?.close();
  await browser?.close();
  await api.dispose();
  fs.rmSync(path.join(output, 'credentials.json'), {force: true});
  const rawVideo = path.join(output, 'raw-video');
  receipt.rawVideoFiles = fs.existsSync(rawVideo) ? fs.readdirSync(rawVideo).filter((file) => file.endsWith('.webm')) : [];
  save();
  console.log(JSON.stringify({status: receipt.status, output, observations: receipt.observations.length, failure: receipt.failure?.split('\n')[0]}));
}
