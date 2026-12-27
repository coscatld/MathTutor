"use strict";

const assert = require("node:assert/strict");
const { spawnSync } = require("node:child_process");
const { createHash } = require("node:crypto");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");
const test = require("node:test");

const script = path.resolve(__dirname, "../scripts/compare-package-size.cjs");
const run = (...files) => spawnSync(process.execPath, [script, ...files], { encoding: "utf8" });
function success(...files) {
  const result = run(...files);
  assert.equal(result.status, 0, result.stderr);
  return JSON.parse(result.stdout);
}

// Header fixtures exercise the CLI and arithmetic, never used as release measurements.
function fixtures(t) {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), "mt-size-"));
  t.after(() => fs.rmSync(dir, { recursive: true, force: true }));
  return (name, size) => {
    const file = path.join(dir, name);
    const bytes = Buffer.alloc(size, 17);
    if (/\.exe$/i.test(name)) {
      bytes.write("MZ");
      bytes.writeUInt32LE(128, 60);
      bytes.write("PE\0\0", 128);
    } else bytes.write("koly", size - 512);
    fs.writeFileSync(file, bytes);
    return file;
  };
}

test("DMG comparison hashes every byte and reports decimal MB and signed deltas", t => {
  const make = fixtures(t);
  const old = make("原始 包.dmg", 2_000_000);
  const next = make("candidate.DMG", 1_500_000);
  const r = success(old, next);
  assert.equal(r.platform, "macOS");
  assert.equal(r.bytes_per_mb, 1_000_000);
  assert.equal(r.before.bytes, 2_000_000);
  assert.equal(r.after.mb, 1.5);
  assert.equal(r.delta_bytes, -500_000);
  assert.equal(r.delta_mb, -0.5);
  assert.equal(r.reduction_percent, 25);
  for (const [item, file] of [[r.before, old], [r.after, next]]) {
    assert.equal(item.sha256, createHash("sha256").update(fs.readFileSync(file)).digest("hex"));
  }
});

test("single EXE has no baseline or implied savings, growth is negative savings", t => {
  const make = fixtures(t);
  const old = make("one.exe", 2_000);
  const single = success(old);
  assert.equal(single.platform, "Windows");
  assert.equal(single.artifact.bytes, 2_000);
  assert.equal(single.artifact.mb, 0.002);
  assert.ok(!("before" in single || "reduction_percent" in single || "delta_bytes" in single));
  const growth = success(old, make("two.EXE", 2_500));
  assert.equal(growth.reduction_percent, -25);
  assert.equal(growth.delta_bytes, 500);
  assert.equal(success(old, old).reduction_percent, 0);
});

test("invalid arguments, missing, empty, mislabeled, mixed and non-file inputs fail without JSON", t => {
  const make = fixtures(t);
  const exe = make("win.exe", 1024);
  const dmg = make("mac.dmg", 1024);
  const dir = path.dirname(exe);
  const empty = path.join(dir, "empty.exe");
  const html = path.join(dir, "error.dmg");
  const folder = path.join(dir, "folder.exe");
  fs.writeFileSync(empty, "");
  fs.writeFileSync(html, "<html>404</html>");
  fs.mkdirSync(folder);
  for (const args of [[], [exe, exe, exe], [exe, dmg], [exe + ".zip"], [exe + ".exe"], [empty], [html], [folder]]) {
    const result = run(...args);
    assert.equal(result.status, 1);
    assert.ok(result.stderr.trim());
    assert.equal(result.stdout, "");
  }
});
