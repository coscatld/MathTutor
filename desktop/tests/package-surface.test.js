"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const minimatchModule = require("minimatch");

const minimatch = minimatchModule.minimatch || minimatchModule;
const desktop = path.resolve(__dirname, "..");
const policy = JSON.parse(fs.readFileSync(path.join(desktop, "package_allowlist.json"), "utf8"));
const config = require(path.join(desktop, "electron-builder.config.cjs"));

function resourceSelected(target, relative) {
  const resource = config.extraResources.find((item) => item.to === target);
  const positives = resource.filter.filter((item) => !item.startsWith("!"));
  const negatives = resource.filter.filter((item) => item.startsWith("!")).map((item) => item.slice(1));
  return positives.some((pattern) => minimatch(relative, pattern, { dot: true }))
    && !negatives.some((pattern) => minimatch(relative, pattern, { dot: true }));
}

function sourceSelected(relative) {
  return resourceSelected("python-app/mathtutor", relative);
}

test("desktop trims build outputs without removing offline runtime dependencies", () => {
  assert.equal(config.compression, "maximum");
  for (const locale of ["en", "en-US", "zh-CN", "zh-TW", "zh_CN", "zh_TW"]) {
    assert.ok(config.electronLanguages.includes(locale), locale);
  }
  const runtime = file => resourceSelected("python-runtime", file);
  for (const site of ["Lib/site-packages", "lib/python3.12/site-packages"]) {
    for (const file of ["numpy/tests/test_numpy.py", "numpy/linalg/tests/test_linalg.py"]) {
      assert.equal(runtime(`${site}/${file}`), false, file);
    }
    for (const file of ["numpy/testing/__init__.py", "numpy/linalg/__init__.py",
      "numpy/_core/_multiarray_umath.pyd", "numpy.libs/openblas.dll", "sqlcipher3/_sqlite3.so",
      "numpy-2.5.dist-info/licenses/LICENSE.txt"]) {
      assert.equal(runtime(`${site}/${file}`), true, file);
    }
  }
  for (const file of ["lib/libpython3.12.a", "lib/python3.12/config-3.12-darwin/libpython3.12.a",
    "lib/python3.12/test/test_os.py"]) assert.equal(runtime(file), false, file);
  for (const file of ["python312.zip", "python312._pth", "lib/libpython3.12.dylib",
    "lib/python3.12/sqlite3/dbapi2.py", "lib/python3.12/unittest/__init__.py"]) {
    assert.equal(runtime(file), true, file);
  }
});

test("standalone server, vendor and static assets omit maps and keep production files", () => {
  for (const target of ["web", "web/vendor_modules", "web/.next-mathtutor/static"]) {
    for (const file of ["chunks/a.js", "app.css", "server.mjs", "index.cjs"]) {
      assert.equal(resourceSelected(target, file), true, file);
      assert.equal(resourceSelected(target, file + ".map"), false, file);
    }
  }
  assert.equal(resourceSelected("web", ".next-mathtutor/cache/foo"), false);
  assert.equal(resourceSelected("web", ".next-mathtutor/server/chunks/shared.js"), true);
  assert.equal(resourceSelected("web/vendor_modules", "next/package.json"), true);
  assert.equal(resourceSelected("web/vendor_modules", "next/LICENSE"), true);
});

function javascriptText(root) {
  let combined = "";
  for (const entry of fs.readdirSync(root, { withFileTypes: true })) {
    const full = path.join(root, entry.name);
    if (entry.isDirectory()) combined += javascriptText(full);
    else if (entry.isFile() && entry.name.endsWith(".js")) {
      combined += fs.readFileSync(full, "utf8");
    }
  }
  return combined;
}

test("package allowlist retains each production entrypoint and runtime asset", () => {
  const required = [
    "api/product_app.py",
    "infrastructure/verifier_worker.py",
    "release_probe.py",
    "infrastructure/migrations/env.py",
    "infrastructure/migrations/script.py.mako",
    "infrastructure/migrations/versions/008_document_chunk_fts.py",
    "infrastructure/migrations/versions/009_conversation_workspace.py",
    "application/practice_release.py",
    "question_bank/catalog_k12_v1.json",
    "question_bank/curriculum_questions_v2.json",
  ];
  for (const relative of required) {
    assert.equal(sourceSelected(relative), true, `required source excluded: ${relative}`);
  }
});

test("known generic execution and research surfaces cannot enter python-app", () => {
  const forbiddenExamples = [
    "agents/chat/capability.py",
    "agents/research/capability.py",
    "agents/math_animator/capability.py",
    "book/agents/writer.py",
    "capabilities/subagent/capability.py",
    "services/mcp/client.py",
    "services/search/providers/tavily.py",
    "services/subagent/process.py",
    "tools/exec_tool.py",
    "tools/web_search.py",
    "runtime/orchestrator.py",
  ];
  for (const relative of forbiddenExamples) {
    assert.equal(sourceSelected(relative), false, `forbidden source selected: ${relative}`);
  }
});

test("feature-only third-party runtimes and generic generated routes are excluded", () => {
  const runtime = config.extraResources.find((item) => item.to === "python-runtime");
  for (const featurePackage of policy.python_runtime.forbidden_feature_packages) {
    assert.ok(
      runtime.filter.includes(`!**/site-packages/${featurePackage}`),
      `runtime deny missing: ${featurePackage}`,
    );
  }
  const web = config.extraResources.find((item) => item.to === "web");
  for (const route of policy.web.exclude_generated_routes) {
    assert.ok(web.filter.includes(route.startsWith("!") ? route : `!${route}`));
  }
});

test("project license and third-party notices are explicit package resources", () => {
  const targets = new Set(config.extraResources.map((item) => item.to));
  assert.ok(targets.has("licenses/LICENSE"));
  assert.ok(targets.has("licenses/THIRD_PARTY_NOTICES.md"));
});

test("final artifact has no forbidden source paths", {
  skip: !process.env.MATHTUTOR_PACKAGE_APP,
}, () => {
  const resources = path.join(process.env.MATHTUTOR_PACKAGE_APP, "Contents", "Resources");
  for (const forbidden of policy.forbidden_artifact_paths) {
    assert.equal(fs.existsSync(path.join(resources, forbidden)), false, forbidden);
  }
  for (const required of [
    "python-app/mathtutor/api/product_app.py",
    "python-app/mathtutor/infrastructure/verifier_worker.py",
    "python-app/mathtutor/infrastructure/migrations/versions/008_document_chunk_fts.py",
    "python-app/mathtutor/infrastructure/migrations/versions/009_conversation_workspace.py",
    "licenses/LICENSE",
    "licenses/THIRD_PARTY_NOTICES.md",
  ]) {
    assert.equal(fs.existsSync(path.join(resources, required)), true, required);
  }
});

test("final artifact frontend uses the standalone v2 auth contract", {
  skip: !process.env.MATHTUTOR_PACKAGE_APP,
}, () => {
  const webBuild = path.join(
    process.env.MATHTUTOR_PACKAGE_APP,
    "Contents",
    "Resources",
    "web",
    ".next-mathtutor",
    "static",
  );
  const bundled = javascriptText(webBuild);
  assert.match(bundled, /\/api\/v2\/auth\/status/);
  assert.match(bundled, /\/api\/v2\/auth\/register/);
  assert.match(bundled, /\/api\/v2\/auth\/login/);
  assert.doesNotMatch(bundled, /\/api\/v1\/auth\//);
});

test("distribution omits the build installer, preserving licenses and runtime modules", () => {
  for (const site of ["Lib/site-packages", "lib/python3.12/site-packages"]) {
    assert.equal(resourceSelected("python-runtime", site + "/pip/_internal/cli.py"), false);
    for (const file of ["pip-26.dist-info/licenses/LICENSE.txt", "pypdf/__init__.py", "sqlcipher3/__init__.py"]) {
      assert.equal(resourceSelected("python-runtime", site + "/" + file), true);
    }
  }
  assert.equal(resourceSelected("python-runtime", "bin/python3.12"), true);
  assert.equal(resourceSelected("python-runtime", "lib/python3.12/ensurepip/__init__.py"), true);
  assert.equal(resourceSelected("python-runtime", "bin/pip3.12"), false);
});

test("remove only the duplicate Sharp fallback when native codec is verified", (t) => {
  const { selectCodec } = require("../scripts/native-image-codec.cjs");
  const root = fs.mkdtempSync(path.join(require("node:os").tmpdir(), "mt-codec-"));
  t.after(() => fs.rmSync(root, {recursive: true}));
  const resource = { from: root, filter: ["**/*"] };
  selectCodec(resource, () => true);
  assert.deepEqual(resource.filter, ["**/*"]);
  fs.mkdirSync(path.join(root, "@img", "sharp-wasm32"), {recursive: true});
  selectCodec(resource, () => false);
  assert.deepEqual(resource.filter, ["**/*"]);
  selectCodec(resource, () => true);
  assert.deepEqual(resource.filter, ["**/*", "!@img/sharp-wasm32/**"]);
});
