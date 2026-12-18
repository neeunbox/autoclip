/** 게시 방법 튜토리얼은 공식 사이트에 있고, 앱 안에서는 진입점만 제공해 나중에 단계를 바꿔도 배포 없이 가능. */
export const PUBLISH_GUIDE_ORIGIN = 'https://zhouxiaoka.github.io/autoclip_intro'
export const PUBLISH_GUIDE_PATH = '/guides/publish/'

const LANGS = ['zh', 'en', 'ja', 'ko', 'es', 'pt', 'ru', 'fr'] as const

export function publishGuideHref(lang?: string): string {
  const raw = (lang || '').toLowerCase().replace('_', '-')
  const code = raw.split('-')[0]
  const q = (LANGS as readonly string[]).includes(code) ? code : 'en'
  return `${PUBLISH_GUIDE_ORIGIN}${PUBLISH_GUIDE_PATH}?lang=${q}`
}
