"use strict";

// Next traces both the target-native Sharp addon and its optional WASM fallback.
// On a native builder, test the real traced dependency before omitting the latter.
// Never resolve against a developer's project-level node_modules by accident.
const fs = require("node:fs");
const path = require("node:path");
const { execFileSync } = require("node:child_process");

const fallback = "@img/sharp-wasm32";
function hasNativeCodec(modules) {
  try {
    execFileSync(process.execPath, [__filename, modules], {
      env: { ...process.env, NODE_PATH: modules, NODE_OPTIONS: "" },
      cwd: modules, stdio: "pipe", timeout: 15000,
    });
    return true;
  } catch {
    return false;
  }
}

function selectCodec(resource, probe = hasNativeCodec) {
  if (!resource || !fs.existsSync(path.join(resource.from, fallback))) return;
  if (probe(resource.from)) {
    resource.filter.push("!" + fallback + "/**");
    console.log("  • native Sharp PNG round trip passed, omitting redundant WASM");
  } else {
    console.log("  • native Sharp probe unavailable, retaining fallback");
  }
}

async function probeRoundTrip(modules) {
  const sharp = require(path.resolve(modules, "sharp"));
  const bytes = await sharp({ create: { width: 2, height: 3, channels: 3, background: "white" } }).png().toBuffer();
  const decoded = await sharp(bytes).raw().toBuffer();
  if (decoded.length !== 18 || !decoded.every(value => value === 255)) throw new Error("PNG round trip failed");
  const prefix = path.resolve(modules, "@img", "sharp-" + process.platform + "-" + process.arch) + path.sep;
  if (!Object.keys(require.cache).some(file => file.startsWith(prefix) && file.endsWith(".node"))) {
    throw new Error("No local native Sharp addon was loaded");
  }
}

if (require.main === module) {
  probeRoundTrip(process.argv[2]).catch(error => { console.error(error.message); process.exitCode = 1; });
}
module.exports = { hasNativeCodec, selectCodec };
