import { t } from '../../i18n'
import type { Packaging } from './types'

/** Template name shown on result cards and in the editor. */
export function packagingLabel(packaging: Packaging): string {
  if (packaging.template === 'podcast_en') return t('팟캐스트형')
  const bilingual = packaging.captions_enabled !== false && packaging.source_language === 'en' && !packaging.burned_captions && packaging.cues.some(cue => cue.original.trim() && /[㐀-鿿]/.test(cue.text))
  return bilingual ? t('인터뷰형 · 중영 자막') : t('인터뷰형')
}

/** Describe actual retained captions, including old drafts with an empty fallback. */
export function packagingFallbackHint(packaging: Packaging, warnings: string[] = [], subtitlesRequested = true): string {
  if (!packaging.fallback) return ''
  const hasCaptions = packaging.cues.length > 0 || packaging.burned_captions || (warnings.includes('包装未能完整生成，已使用原字幕') || warnings.includes('꾸밈을 완전히 만들지 못해 원본 자막을 사용합니다'))
  // Captions switched off (or caption-free visual highlights): never claim captions were kept.
  if (!subtitlesRequested) return ''
  if (packaging.cues.length && packaging.fallback_captions === 'source') return t('스타일을 완성하지 못했습니다. 원문 자막은 유지되었으며 번역은 없습니다.')
  if (packaging.cues.length && packaging.fallback_captions === 'translated') return t('스타일을 완성하지 못했습니다. 번역 자막은 유지되었습니다.')
  return hasCaptions ? t('꾸밈은 미완성이지만 사용 가능한 자막은 유지했습니다') : t('꾸밈이 미완성이며 현재 자막을 사용할 수 없습니다')
}
