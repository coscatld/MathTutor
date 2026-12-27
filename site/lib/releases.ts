export const RELEASE_TAG = 'desktop-20261125';
export const RELEASE_URL = `https://github.com/coscatld/MathTutor/releases/tag/${RELEASE_TAG}`;

export type PlatformId = 'windows-x64' | 'macos-arm64';

export type ReleaseAsset = {
  id: PlatformId;
  filename: string;
  sizeBytes: number;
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
    filename: 'MathTutor-windows-x64.exe',
    sizeBytes: 143_189_532,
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
  url: `https://github.com/coscatld/MathTutor/releases/download/${RELEASE_TAG}/${asset.filename}`,
}));
