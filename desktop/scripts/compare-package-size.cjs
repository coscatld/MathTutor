"use strict";

// Measure installers as shipped. Never execute them or extrapolate from unpacked files.
const { createHash } = require("node:crypto");
const fs = require("node:fs");
const path = require("node:path");

const usage = "Usage: node desktop/scripts/compare-package-size.cjs [before.dmg] after.dmg  (or .exe)";
const MB = 1_000_000;

function measure(file, format) {
  const stat = fs.statSync(file);
  if (!stat.isFile() || !stat.size) throw new Error(`Expected a nonempty regular file: ${file}`);
  const fd = fs.openSync(file, "r");
  try {
    // Reject common download errors such as an HTML page saved with an installer suffix.
    // This checks file format only, not authenticity or installability.
    const buffer = Buffer.alloc(1024 * 1024);
    const matches = (offset, value) => offset >= 0 &&
      fs.readSync(fd, buffer, 0, value.length, offset) === value.length &&
      buffer.toString("latin1", 0, value.length) === value;
    const valid = format === "dmg"
      ? matches(stat.size - 512, "koly")
      : matches(0, "MZ") && fs.readSync(fd, buffer, 0, 4, 60) === 4 &&
        matches(buffer.readUInt32LE(0), "PE\0\0");
    if (!valid) throw new Error(`Unexpected .${format} signature: ${file}`);

    const hash = createHash("sha256");
    let bytes = 0;
    for (;;) {
      const n = fs.readSync(fd, buffer, 0, buffer.length, bytes);
      if (!n) break;
      hash.update(buffer.subarray(0, n));
      bytes += n;
    }
    const end = fs.fstatSync(fd);
    if (bytes !== stat.size || end.size !== bytes || stat.mtimeMs !== end.mtimeMs) {
      throw new Error(`File changed while measuring: ${file}`);
    }
    return { name: path.basename(file), bytes, mb: bytes / MB, sha256: hash.digest("hex") };
  } finally {
    fs.closeSync(fd);
  }
}

function report(files) {
  if (files.length < 1 || files.length > 2) throw new Error(usage);
  const formats = files.map(file => path.extname(file).slice(1).toLowerCase());
  const format = formats[0];
  if (!["exe", "dmg"].includes(format) || formats.some(f => f !== format)) {
    throw new Error("Use one or two installers of the same format (.dmg or .exe).");
  }
  const metadata = { platform: format === "dmg" ? "macOS" : "Windows", format, bytes_per_mb: MB };
  if (files.length === 1) return { ...metadata, artifact: measure(files[0], format) };
  const [before, after] = files.map(file => measure(file, format));
  const delta_bytes = after.bytes - before.bytes;
  return {
    ...metadata, before, after, delta_bytes, delta_mb: delta_bytes / MB,
    reduction_percent: Number(((before.bytes - after.bytes) * 100 / before.bytes).toFixed(6)),
  };
}

try {
  console.log(JSON.stringify(report(process.argv.slice(2)), null, 2));
} catch (error) {
  console.error(error.message);
  process.exitCode = 1;
}
