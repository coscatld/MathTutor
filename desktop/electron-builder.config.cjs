"use strict";

const fs = require("node:fs");
const path = require("node:path");

const projectDir = __dirname;
const repoDir = path.resolve(projectDir, "..");
// Ad-hoc integrity signatures do not establish a publisher identity. Never
// enable hardened library validation without an Apple-issued signing team.
const adHoc = process.env.MATHTUTOR_ADHOC_SIGN === "1";
if (adHoc && process.env.MATHTUTOR_PUBLIC_RELEASE === "1") {
  throw new Error("Public signed releases cannot use ad-hoc signing");
}
const packageAllowlist = JSON.parse(
  fs.readFileSync(path.join(projectDir, "package_allowlist.json"), "utf8"),
);

function exclude(pattern) {
  return pattern.startsWith("!") ? pattern : `!${pattern}`;
}

const pythonSourceFilter = [
  ...packageAllowlist.python_source.include,
  ...packageAllowlist.python_source.exclude.map(exclude),
];

const runtimeFeatureExclusions = packageAllowlist.python_runtime.forbidden_feature_packages.flatMap(
  (pattern) => [
    `!**/site-packages/${pattern}`,
    `!**/site-packages/${pattern}/**`,
  ],
);

// Paths are declarations only. beforePack validates build outputs and resolves
// the explicitly provisioned target runtime before electron-builder copies files.
const nextStandalone = path.join(repoDir, "web", ".next-mathtutor", "standalone");
const nextStatic = path.join(repoDir, "web", ".next-mathtutor", "static");
const webFilter = ["**/*", ...packageAllowlist.web.exclude_build_artifacts.map(exclude)];

module.exports = {
  appId: "com.mathtutor.product",
  productName: "MathTutor",
  directories: { output: "dist", buildResources: "build" },
  artifactName: "${productName}-${version}-${os}-${arch}.${ext}",
  beforePack: "scripts/before-pack.cjs",
  afterPack: "scripts/after-pack-macos.cjs",
  afterSign: "scripts/after-sign-macos.cjs",
  artifactBuildCompleted: "scripts/verify-macos-dmg.cjs",
  asar: true,
  compression: "maximum",
  // Chromium ships .lproj on macOS and .pak on Windows/Linux.
  electronLanguages: ["en", "en-US", "en-GB", "en_US", "en_GB", "zh", "zh-CN", "zh-TW", "zh_CN", "zh_TW"],
  files: ["main.js", "preload.js", "runtime/**/*", "package.json", "build/icon.png"],
  extraResources: [
    {
      from: nextStandalone,
      to: "web",
      // Next standalone can retain a build-time rimraf symlink whose target
      // is outside the copied tree.  A broken symlink makes strict codesign
      // verification fail and is not used by the production server.
      filter: [
        ...webFilter,
        "!**/.next-mathtutor/node_modules/rimraf-*",
        ...packageAllowlist.web.exclude_generated_routes.map(exclude),
      ],
    },
    // Next's standalone output deliberately omits browser assets. They must
    // be copied beside the standalone server at its configured distDir or the
    // HTML loads while every client JS/CSS request returns 404.
    { from: nextStatic, to: "web/.next-mathtutor/static", filter: [...webFilter] },
    { from: path.join(repoDir, "web", "public"), to: "web/public" },
    // electron-builder intentionally filters a top-level directory named
    // node_modules from generic resources. Copy it under a neutral runtime
    // name and expose it through NODE_PATH in main.js.
    { from: path.join(nextStandalone, "node_modules"), to: "web/vendor_modules", filter: [...webFilter] },
    {
      from: path.join(repoDir, "src", "mathtutor"),
      to: "python-app/mathtutor",
      filter: pythonSourceFilter,
    },
    {
      from: path.join(repoDir, ".runtime", "target-runtime-not-resolved"),
      to: "python-runtime",
      filter: [
        "**/*",
        "!**/__pycache__",
        "!**/__pycache__/**",
        "!**/*.pyc",
        "!**/*.pyo",
        "!**/site-packages/__editable__.mathtutor-*.pth",
        "!**/site-packages/__editable___mathtutor_*_finder.py",
        "!**/site-packages/mathtutor",
        "!**/site-packages/mathtutor/**",
        "!**/site-packages/mathtutor-*.dist-info",
        "!**/site-packages/mathtutor-*.dist-info/**",
        "!**/site-packages/deeptutor",
        "!**/site-packages/deeptutor/**",
        "!**/site-packages/deeptutor-*.dist-info",
        "!**/site-packages/deeptutor-*.dist-info/**",
        ...runtimeFeatureExclusions,
        ...packageAllowlist.python_runtime.exclude_build_artifacts.map(exclude),
      ],
    },
    { from: path.join(repoDir, "LICENSE"), to: "licenses/LICENSE" },
    {
      from: path.join(repoDir, "THIRD_PARTY_NOTICES.md"),
      to: "licenses/THIRD_PARTY_NOTICES.md",
    },
  ],
  mac: {
    icon: "build/icon.icns",
    target: [{ target: "dmg", arch: ["arm64"] }],
    category: "public.app-category.education",
    ...(adHoc ? { identity: "-" } : {}),
    hardenedRuntime: !adHoc,
    gatekeeperAssess: false,
    entitlements: "build/entitlements.mac.plist",
    entitlementsInherit: "build/entitlements.mac.plist",
  },
  dmg: { sign: false },
  win: { icon: "build/icon.ico", target: [{ target: "nsis", arch: ["x64"] }] },
  nsis: {
    installerIcon: "build/icon.ico",
    uninstallerIcon: "build/icon.ico",
    oneClick: false,
    allowToChangeInstallationDirectory: true,
    perMachine: false,
  },
  linux: {
    icon: "build/icon.png",
    target: [{ target: "AppImage", arch: ["x64"] }],
    category: "Education",
  },
};
