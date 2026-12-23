const {Server} = require("node:http");
const {dirname, join} = require("node:path");

const packagePath = require.resolve("@remotion/cli/package.json");
const entry = join(dirname(packagePath), require(packagePath).bin.remotion);
if (process.argv.length !== 2) {
  throw new Error("This private studio does not accept command-line overrides.");
}

// Remotion Studio 4.0.550 otherwise binds every interface. Limit its HTTP
// server in this dedicated process; fail closed if its listen API changes.
const listen = Server.prototype.listen;
Server.prototype.listen = function (options, ...rest) {
  if (!options || typeof options !== "object" || options.port !== 5181) {
    throw new Error("Showcase Studio requires loopback port 5181.");
  }
  return listen.call(this, {...options, host: "127.0.0.1"}, ...rest);
};

process.argv = [process.execPath, entry, "studio", "src/index.ts",
  "--port=5181", "--no-open", "--disable-ask-ai", "--disable-git-source"];
require(entry);
