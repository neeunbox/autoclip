import { useState } from 'react'
import { t } from '../../i18n'
import { Section } from '../../ui'
import { useFlag } from '../../analytics/flags'
import ImportPreferences from '../studio/ImportPreferences'
import { readImportPreferences, writeImportPreferences } from '../studio/importPreferencesStore'
import { defaultImportOptions } from '../studio/types'

/** Advanced import preferences leave the home page while the legacy-entry flag is on. */
export default function ImportPreferenceSettings() {
  const enabled = useFlag('hide_legacy_entrypoints') === true
  const [value, setValue] = useState(() => readImportPreferences() || { ...defaultImportOptions })
  if (!enabled) return null
  return <Section title={t('제작 환경설정')} description={t('이 설정은 다음 가져오기에 쓰입니다. 홈에서는 따로 열리지 않습니다.')}>
    <ImportPreferences value={value} onChange={next => { setValue(next); writeImportPreferences(next) }} />
  </Section>
}
