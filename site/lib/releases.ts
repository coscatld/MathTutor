export const RELEASE_TAG = 'v1.0.0';
export const RELEASE_URL = `https://github.com/coscatld/MathTutor/releases/tag/${RELEASE_TAG}`;
export const SOURCE_URL = `https://github.com/coscatld/MathTutor/archive/refs/tags/${RELEASE_TAG}.zip`;
export const REPORT_URL = `https://github.com/coscatld/MathTutor/blob/${RELEASE_TAG}/docs/eval/V4.md`;

// The installers are a separate build. Their integrity data stays with their original tag.
export const DESKTOP_TAG = 'desktop-20261125';
export const DESKTOP_URL = `https://github.com/coscatld/MathTutor/releases/tag/${DESKTOP_TAG}`;

export type PlatformId = 'windows-x64' | 'macos-arm64';

export type ReleaseAsset = {
  id: PlatformId;
  filename: string;
  sizeBytes: number;
  sha256: string;
  url: string;
  os: string;
  arch: string;
  notes: string;
  notesEn: string;
};

// Exact download sizes from the GitHub release assets for DESKTOP_TAG.
const installers: Omit<ReleaseAsset, 'url'>[] = [
  {
    id: 'windows-x64',
    filename: 'MathTutor-windows-x64.exe',
    sizeBytes: 143_189_532,
    sha256: 'b54bf0b7e32f5d757c36fb0f5bb2a8a97df6415800d6962a35b046722ca9475e',
    os: 'Windows 10/11',
    arch: 'x64',
    notes: '打开安装程序，按向导完成安装。',
    notesEn:
      'Open the installer and follow the setup wizard.',
  },
  {
    id: 'macos-arm64',
    filename: 'MathTutor-mac-arm64.dmg',
    sizeBytes: 186_497_194,
    sha256: '7dd9220defe18f059a2e22cdcb536293ce3bb7a2e3a6024ecf11a4796ac8d726',
    os: 'macOS',
    arch: 'Apple Silicon',
    notes:
      '打开磁盘映像，将 MathTutor 拖入“应用程序”。',
    notesEn:
      'Open the disk image and drag MathTutor into Applications.',
  },
];

export const CURRENT_ASSETS: ReleaseAsset[] = installers.map((asset) => ({
  ...asset,
  url: `https://github.com/coscatld/MathTutor/releases/download/${DESKTOP_TAG}/${asset.filename}`,
}));
