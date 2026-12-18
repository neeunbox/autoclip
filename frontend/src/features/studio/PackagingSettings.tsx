import { Switch } from 'antd'
import { t } from '../../i18n'
import { Row, Segmented } from '../../ui'
import { packagingLabel, packagingFallbackHint } from './packagingLabel'
import type { Draft, Packaging } from './types'
import { effectiveSubtitles } from './subtitleState'

const TITLE_MAX: Partial<Record<Packaging['audience_language'], number>> = {
  zh: 12, 'zh-Hant': 12, en: 36, ja: 16, fa: 36, ko: 20, th: 28, hi: 32,
}
const STYLES: Record<Packaging['template'], { value: NonNullable<Packaging['style']>; label: string }[]> = {
  interview_zh: [{ value: 'classic', label: '클래식' }, { value: 'boxed', label: '자막 바' }, { value: 'spotlight', label: '포커스' }],
  podcast_en: [{ value: 'pop', label: '단어 팝' }, { value: 'boxed', label: '자막 바' }, { value: 'cinematic', label: '시네마틱' }],
}

/**
 * Editing for automatic template packaging. This release only allows the two title lines and
 * the editor tags switch; captions, nameplates and tags themselves come from the template.
 */
export default function PackagingSettings({ draft, patch }: { draft: Draft; patch: (changes: Partial<Draft>) => void }) {
  const packaging = draft.packaging
  if (!packaging) return null
  const fallbackHint = packagingFallbackHint(packaging, [], effectiveSubtitles(draft))
  const max = TITLE_MAX[packaging.audience_language] ?? 36
  const lines = [packaging.title_lines[0] ?? '', packaging.title_lines[1] ?? '']
  const update = (changes: Partial<Packaging>) => {
    if (changes.captions_enabled !== undefined) {
      patch({
        subtitles: changes.captions_enabled,
        packaging: {
          ...packaging,
          ...changes,
          ...(changes.captions_enabled === true ? { burned_captions: false } : {}),
        },
      })
      return
    }
    patch({ packaging: { ...packaging, ...changes } })
  }
  const setLine = (index: number, value: string) => {
    const next = [...lines]
    next[index] = value.slice(0, max)
    // Lines stay in place while typing (saving drops empty ones); only an empty second line is dropped.
    update({ title_lines: next[1].trim() ? next : [next[0]] })
  }
  const styleOptions = STYLES[packaging.template as keyof typeof STYLES]
  return <>
    <Row stack label={t('模板')} hint={t('자막, 이름표, 레이아웃은 선택한 플랫폼에 맞춰 템플릿이 자동으로 만듭니다.')}>
      <span className="studio-muted">{packagingLabel(packaging)}{fallbackHint ? ` · ${fallbackHint}` : ''}</span>
    </Row>
    {styleOptions && styleOptions.length > 0 && <Row stack label={t('스타일')} hint={t('자막과 모션의 느낌을 바꿉니다. 레이아웃과 색상은 그대로입니다.')}>
      <Segmented size="sm" ariaLabel={t('스타일')} value={packaging.style ?? styleOptions[0].value}
        options={styleOptions.map(option => ({ value: option.value, label: t(option.label) }))}
        onChange={value => update({ style: value as Packaging['style'] })} />
    </Row>}
    <Row stack label={t('标题')} hint={packaging.template === 'interview_zh' ? t('영상 내내 위쪽에 표시되며 두 번째 줄은 강조색입니다.') : t('처음 약 3초 동안 표시됩니다.')}>
      {lines.map((line, index) => <input key={index} className="ac-input" aria-label={t('제목 {{n}}번째 줄', { n: index + 1 })} maxLength={max}
        value={line} placeholder={index === 0 ? t('첫째 줄') : t('둘째 줄 (선택)')} onChange={e => setLine(index, e.target.value)} />)}
    </Row>
    <Row label={t('자막')} hint={t('끄면 자막을 입히지 않습니다. 제목과 이름표는 유지됩니다.')}>
      <Switch size="small" checked={packaging.captions_enabled !== false} onChange={checked => update({ captions_enabled: checked })} aria-label={t('자막')} />
    </Row>
    <Row label={t('화면 제목 / 오프닝')} hint={t('끄면 영상의 오프닝 타이틀 카드와 상단 제목을 숨깁니다.')}>
      <Switch size="small" checked={packaging.title_enabled !== false} onChange={checked => update({ title_enabled: checked })} aria-label={t('화면 제목 / 오프닝')} />
    </Row>
    {(Boolean(packaging.issue) || packaging.issue_enabled === false || (packaging.template as string) === 'editorial') && <Row label={t('원본 채널/출처')} hint={t('끄면 영상 내 원본 채널 이름과 출처 표기를 숨깁니다.')}>
      <Switch size="small" checked={packaging.issue_enabled !== false} onChange={checked => update({ issue_enabled: checked })} aria-label={t('원본 채널/출처')} />
    </Row>}
    {packaging.template === 'interview_zh' && <Row label={t('코멘트 태그')} hint={t('핵심 문장에 뜨는 짧은 편집 코멘트입니다.')}>
      <Switch size="small" checked={packaging.tags_enabled} disabled={!packaging.tags.length} onChange={checked => update({ tags_enabled: checked })} aria-label={t('코멘트 태그')} />
    </Row>}
  </>
}
