import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Btn, Dialog } from '../../ui'
import ImportPreferences from './ImportPreferences'
import PlatformPicker from './PlatformPicker'
import { errorText, studioApi } from './api'
import { useOutputLanguages } from './outputLanguages'
import { defaultImportOptions, type ImportPlan, type ImportOptions } from './types'

interface Props {
  projectId: string
  plan?: ImportPlan
  remake?: boolean
  initialPlatforms?: string[]
  existingPlatforms?: string[]
  onClose: () => void
  onSubmitted: () => void
}

export default function PlanEditDialog({ projectId, plan, remake, initialPlatforms, existingPlatforms, onClose, onSubmitted }: Props) {
  const { t, i18n } = useTranslation()
  const uiLocale = i18n?.language
  const outputLanguages = useOutputLanguages(uiLocale)
  const [platforms, setPlatforms] = useState<string[]>(() => {
    if (initialPlatforms?.length) return initialPlatforms
    if (existingPlatforms?.length) return existingPlatforms
    if (plan?.overrides?.platforms?.length) return plan.overrides.platforms
    return ['douyin']
  })
  const [value, setValue] = useState<ImportOptions>(() => {
    const previous = plan?.confirmed_preferences
    const firstGoal = plan?.selected_goals?.[0]
    return {
      ...defaultImportOptions,
      ...(remake && plan?.preferences),
      ...plan?.overrides,
      ...(remake && previous),
      ...(remake && firstGoal && plan?.goal_preferences?.[firstGoal]),
    }
  })
  const [initiallyBilingual] = useState(() => value.subtitle_mode === 'bilingual')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  async function submit() {
    if (busy) return
    setBusy(true)
    setError('')
    try {
      if (remake) {
        await studioApi.correctPlan(projectId, {
          ...value,
          ...(value.ui_locale || uiLocale ? { ui_locale: value.ui_locale || uiLocale } : {}),
          goal: 'auto',
          aspect: null,
          platforms,
          auto_start: true,
        })
      } else {
        await studioApi.correctPlan(projectId, { ...value, ...(value.ui_locale || uiLocale ? { ui_locale: value.ui_locale || uiLocale } : {}), auto_start: false })
      }
      onSubmitted()
    } catch (err) {
      setError(errorText(err))
      setBusy(false)
    }
  }

  return <Dialog open title={remake ? t('다시 만들기') : t('제작 계획 조정')}
    description={remake ? t('이 영상으로 새 버전을 만듭니다. 기존 클립은 유지됩니다.') : t('계획을 확인하면 제작을 시작합니다. 기존 초안과 내보낸 영상은 보관됩니다.')}
    onClose={() => { if (!busy) onClose() }}
    footer={<><Btn disabled={busy} onClick={onClose}>{t('취소')}</Btn><Btn variant="cta" loading={busy} onClick={submit}>{remake ? t('다시 만들기 시작') : t('새 계획 생성')}</Btn></>}>
    {remake ? <>
      <PlatformPicker value={platforms} onChange={setPlatforms} disabled={busy} includeOriginal existing={existingPlatforms}
        legend={t('대상 플랫폼')} hint={t('기존 플랫폼을 다시 만들거나 다른 플랫폼과 원본 비율을 추가할 수 있습니다.')} />
      <details className="studio-details">
        <summary>{t('추가 옵션(선택)')}</summary>
        <label className="studio-field">{t('텍스트 언어')}
          <select aria-label={t('텍스트 언어')} disabled={busy} value={value.language}
            onChange={e => {
              const nextLang = e.target.value as ImportOptions['language']
              setValue({ ...value, language: nextLang, ...(nextLang === 'source' && !initiallyBilingual ? { subtitle_mode: 'single' } : {}) })
            }}>
            <option value="source">{t('원본 언어 사용 (권장)')}</option>
            {outputLanguages.map(l => <option key={l.code} value={l.code}>{l.native_name}</option>)}
          </select>
        </label>
        {(value.language !== 'source' || initiallyBilingual || value.subtitle_mode === 'bilingual') && (
          <label className="studio-field" style={{ flexDirection: 'row', alignItems: 'center', gap: 8 }}>
            <input
              type="checkbox"
              disabled={busy}
              checked={value.subtitle_mode === 'bilingual'}
              onChange={e => setValue({ ...value, subtitle_mode: e.target.checked ? 'bilingual' : 'single' })}
            />
            <span>{t('studio.subtitle_mode.keep_original')}</span>
          </label>
        )}
        <label className="studio-field">{t('추가 요청')}
          <input value={value.instruction} maxLength={1000} onChange={e => setValue({ ...value, instruction: e.target.value })} />
        </label>
      </details>
    </> : <>
      <ImportPreferences value={value} onChange={setValue} />
      <label className="studio-field">{t('추가 요청')}
        <input value={value.instruction} maxLength={1000} onChange={e => setValue({ ...value, instruction: e.target.value })} />
      </label>
    </>}
    {error && <p role="alert" className="studio-error">{t(error)}</p>}
  </Dialog>
}
