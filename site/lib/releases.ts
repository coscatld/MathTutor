export const RELEASE_TAG = 'v1.1.0';
export const RELEASE_URL = `https://github.com/coscatld/MathTutor/releases/tag/${RELEASE_TAG}`;
export const SOURCE_URL = `https://github.com/coscatld/MathTutor/archive/refs/tags/${RELEASE_TAG}.zip`;
export const REPORT_URL = `https://github.com/coscatld/MathTutor/tree/${RELEASE_TAG}/docs/eval/phase3`;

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

// Exact download sizes from the GitHub release assets for RELEASE_TAG.
const installers: Omit<ReleaseAsset, 'url'>[] = [
  {
    id: 'windows-x64',
    filename: 'MathTutor-1.1.0-win-x64.exe',
    sizeBytes: 135_075_013,
    sha256: '816e56f2d1b14927e3c575f6ca9f71b57cd22891face862b1777989181d4680c',
    os: 'Windows 10/11',
    arch: 'x64',
    notes: '安装程序未签名，请先核对文件校验值。',
    notesEn:
      'Unsigned installer. Verify the checksum before opening.',
  },
  {
    id: 'macos-arm64',
    filename: 'MathTutor-1.1.0-mac-arm64.dmg',
    sizeBytes: 153_001_074,
    sha256: '6fe6049e6592e16fa79a00512781e5d4ec89d2ae63d11d097d14ac502ce0dd79',
    os: 'macOS',
    arch: 'Apple Silicon',
    notes:
      '应用采用本地签名，未经公证。Gatekeeper 默认会阻止打开。',
    notesEn:
      'Ad-hoc signed without notarization. Gatekeeper blocks opening by default.',
  },
];

export const CURRENT_ASSETS: ReleaseAsset[] = installers.map((asset) => ({
  ...asset,
  url: `https://github.com/coscatld/MathTutor/releases/download/${RELEASE_TAG}/${asset.filename}`,
}));
