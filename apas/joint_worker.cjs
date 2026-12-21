// The launcher verifies the vendored solver and data before starting this isolated process.
const vm = require("node:vm");
const input = require("node:fs").readFileSync(0, "utf8");
const { code, snapshot, catalog } = JSON.parse(input);
const context = vm.createContext({ payload: JSON.stringify([snapshot, catalog]) },
  { codeGeneration: { strings: false, wasm: false } });
const reply = vm.runInContext(
  code + "\nJSON.stringify(jointCoin(...JSON.parse(payload)))",
  context, { timeout: 12000 },
);
if (typeof reply !== "string") throw Error("no result");
process.stdout.write(reply);
