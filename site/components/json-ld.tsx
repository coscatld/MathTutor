import { RELEASE_TAG, RELEASE_URL } from '@/lib/releases';
import { SITE_NAME, SITE_URL, REPO_URL } from '@/lib/site';

export function JsonLd() {
  const data = {
    '@context': 'https://schema.org',
    '@type': 'SoftwareApplication',
    name: SITE_NAME,
    softwareVersion: RELEASE_TAG.slice(1),
    releaseNotes: RELEASE_URL,
    applicationCategory: 'EducationalApplication',
    operatingSystem: 'Windows, macOS',
    license: 'https://www.apache.org/licenses/LICENSE-2.0',
    url: SITE_URL,
    codeRepository: REPO_URL,
    description:
      'Desktop AI math tutor with guided practice, local verification, personalized learning plans and source-linked Zhihu exploration.',
  };
  return (
    <script type="application/ld+json" dangerouslySetInnerHTML={{ __html: JSON.stringify(data) }} />
  );
}
