import type { Locale } from '@/lib/site';

export const messages = {
  zh: {
    htmlLang: 'zh-CN',
    localeName: '简体中文',
    skip: '跳到主要内容',
    nav: {
      home: '首页',
      features: '功能',
      download: '下载',
      architecture: '架构',
      roadmap: '路线图',
      docs: '文档',
      github: 'GitHub',
    },
    theme: { light: '浅色', dark: '深色', system: '跟随系统', toggle: '切换颜色主题' },
    search: '搜索文档',
    hero: { subtitle: '在数迹 MathTutor 逐行检查推导，拖动切线，旋转几何体。下载桌面版，按独立作答记录安排复习。' },
    footer: {
      license: 'Apache-2.0',
      notices: '第三方声明',
    },
    featuresPage: {
      title: '功能与边界',
      intro: '查看数学辅导、学习记录和多来源知识探索能怎样帮助你，以及哪些结果可以核验。',
    },
    downloadPage: {
      title: '下载 MathTutor',
      intro: '逐行订正，分开记录独立作答和受助作答。复习时，数迹会参考答题结果和时间间隔，调整下一题难度。',
      unsignedTitle: '签名与公证状态',
      unsignedBody:
        '这两个包都没有发行者证书。安装前请对照 GitHub Release 核验 SHA-256。若设备只允许受信任的签名应用，可以使用在线体验。升级前请先创建并验证备份。',
    },
    architecturePage: {
      title: '系统架构',
      intro: '学生界面、教学状态、数学核验、学习证据、学生模型与练习推荐分开。LLM 负责语言表达，不负责在支持范围外证明数学正确。',
    },
    roadmapPage: {
      title: '路线图',
      intro: '了解当前可用的学习工具，以及接下来准备扩展的能力。',
      completed: '已完成',
      inProgress: '进行中',
      planned: '规划中',
    },
    notFound: {
      title: '没有找到这个页面',
      body: '链接可能写错，或该语言下没有对应文档。',
      home: '回到首页',
      docs: '打开文档',
    },
  },
  en: {
    htmlLang: 'en',
    localeName: 'English',
    skip: 'Skip to main content',
    nav: {
      home: 'Home',
      features: 'Features',
      download: 'Download',
      architecture: 'Architecture',
      roadmap: 'Roadmap',
      docs: 'Docs',
      github: 'GitHub',
    },
    theme: { light: 'Light', dark: 'Dark', system: 'System', toggle: 'Toggle color theme' },
    search: 'Search docs',
    hero: { subtitle: 'Check your work step by step, move a tangent and rotate a solid. Get MathTutor for desktop to schedule practice based on your independent attempts.' },
    footer: {
      license: 'Apache-2.0',
      notices: 'Third-party notices',
    },
    featuresPage: {
      title: 'Features and limits',
      intro: 'Explore math tutoring, learning records and Zhihu research, including what the app can check.',
    },
    downloadPage: {
      title: 'Download MathTutor',
      intro: 'Review each step and track independent attempts separately from hints. Practice adapts to what you answered and when.',
      unsignedTitle: 'Signing status',
      unsignedBody:
        'Neither package has a publisher certificate. Check SHA-256 against the GitHub release. If your device requires a trusted publisher, try the online lab. Create and verify a backup before upgrading.',
    },
    architecturePage: {
      title: 'Architecture',
      intro: 'Student UI, teaching state, math verification, learning evidence, the student model, and practice recommendation are separate. The LLM owns language, not unsupported mathematical proof.',
    },
    roadmapPage: {
      title: 'Roadmap',
      intro: 'See what you can use today and what is being developed.',
      completed: 'Completed',
      inProgress: 'In progress',
      planned: 'Planned',
    },
    notFound: {
      title: 'Page not found',
      body: 'The URL may be wrong, or this locale has no matching document.',
      home: 'Back home',
      docs: 'Open docs',
    },
  },
} as const;

export type Messages = (typeof messages)[Locale];

export function t(locale: Locale): Messages {
  return messages[locale];
}
