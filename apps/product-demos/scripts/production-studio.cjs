/** Existing private Studio behavior with an explicitly validated capture packet. */
const {Server} = require('node:http');
const path = require('node:path');
const {pathToFileURL} = require('node:url');
const fs = require('node:fs');
const crypto = require('node:crypto');
const {execFileSync} = require('node:child_process');

(async () => {
  if (process.argv.length < 3 || process.argv.length > 4) throw new Error('Use production-studio.cjs PACKET [PORT]');
  const {validatePacket} = await import(pathToFileURL(path.join(__dirname, 'production-render.mjs')).href);
  const {root} = validatePacket(path.resolve(process.argv[2]));
  const port = Number(process.argv[3] ?? 5183);
  if (!Number.isInteger(port) || port < 1024 || port > 65535) throw new Error('Invalid Studio loopback port');
  const listen = Server.prototype.listen;
  Server.prototype.listen = function(options, ...rest) {
    if (!options || typeof options !== 'object' || options.port !== port) throw new Error('Unexpected private Studio listen signature');
    this.once('listening', () => {
      process.title = 'codexify-showcase-studio-' + crypto.createHash('sha256').update(root).digest('hex').slice(0, 12);
      fs.writeFileSync(path.join(root, 'studio-owner.json'), JSON.stringify({pid: process.pid, title: process.title, port, packet: root, started: execFileSync('ps', ['-p', String(process.pid), '-o', 'lstart='], {encoding: 'utf8'}).trim()}, null, 2));
    });
    return listen.call(this, {...options, host: '127.0.0.1'}, ...rest);
  };
  const packageFile = require.resolve('@remotion/cli/package.json');
  const entry = path.join(path.dirname(packageFile), require(packageFile).bin.remotion);
  process.chdir(path.resolve(__dirname, '..'));
  process.argv = [process.execPath, entry, 'studio', 'src/index.ts', '--port=' + port,
    '--public-dir=' + path.join(root, 'public'), '--props=' + path.join(root, 'props.json'),
    '--no-open', '--disable-ask-ai', '--disable-git-source'];
  require(entry);
})().catch(error => {console.error(error); process.exitCode = 1;});
