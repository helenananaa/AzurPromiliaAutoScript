// Run the hash-pinned browser Worker and its simplex chunk without a browser profile.
// The Python caller sends the two scripts and one bounded snapshot, never a device handle.
const vm = require("node:vm");
let input = "";
process.stdin.setEncoding("utf8");
process.stdin.on("data", part => { input += part; });
process.stdin.on("end", async () => {
  const { worker, simplex, snapshot } = JSON.parse(input);
  const context = vm.createContext({ payload: JSON.stringify(snapshot) },
    { codeGeneration: { strings: false, wasm: false } });
  function run(script) {
    return vm.runInContext(script, context, { timeout: 12000 });
  }
  run(`
    globalThis.self = globalThis;
    globalThis.MessageChannel = class { port1 = {}; port2 = {}; };
    globalThis.importScripts = path => {
      if (path !== "/_next/static/chunks/2606.21fc72af16827469.js") throw Error("unexpected chunk");
      self.webpackChunk_N_E.push(self.webpackChunk_N_E.shift());
    };
    globalThis.postMessage = m => {
      if (m.kind === "plan") globalThis.reply = JSON.stringify(m.result.jointCoin);
      if (m.kind === "error") throw Error("planner failed");
    };
  `);
  run(simplex);
  run(worker);
  await run("_N_E");
  run('self.onmessage({data:{id:1, kind:"plan", snapshot:JSON.parse(payload)}})');
  if (typeof context.reply !== "string") throw Error("no result");
  process.stdout.write(context.reply);
});
