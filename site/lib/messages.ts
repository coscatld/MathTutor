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
    hero: { subtitle: '在数迹 MathTutor 里，逐行核验解题步骤，拖动切线、旋转几何体。在线试题，查看 v1.0.0 源码和自适应推理评测。' },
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
      intro: '获取 v1.0.0 源码与评测证据，或下载较早的桌面安装包。',
      notes: '安装说明',
      releases: 'GitHub Releases',
      unsignedTitle: '签名与公证状态',
      unsignedBody:
        '此处的两个历史安装包都没有发行证书签名。Mac 为完整本地 ad-hoc 签名且未公证，首次打开需明确允许；Windows 可能出现 SmartScreen。安装验收记录见发布页。',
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
    hero: { subtitle: 'Check your algebra line by line, move a tangent and rotate a solid. Try MathTutor in your browser and explore the v1.0.0 source and adaptive reasoning results.' },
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
      intro: 'Get the v1.0.0 source and evaluation files, or install the earlier desktop build.',
      notes: 'Install notes',
      releases: 'GitHub Releases',
      unsignedTitle: 'Signing status',
      unsignedBody:
        'Neither archived installer uses a release certificate. The Mac build is fully ad-hoc signed locally and not notarized; first launch requires explicit approval. Windows may show SmartScreen. See the release page for installer acceptance records.',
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
