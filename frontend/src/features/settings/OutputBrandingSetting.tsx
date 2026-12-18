import { settingsApi } from '../../services/api'
import { t } from '../../i18n'
import { beginExperience } from '../../analytics/experience'
import AppSwitchRow from './AppSwitchRow'

export function readOutputBranding(): Promise<boolean> {
  return settingsApi.getOutputBranding().then(settings => settings.enabled)
}

export function writeOutputBranding(value: boolean): Promise<boolean> {
  const finish = beginExperience('output_branding_save', { section: 'app', brand_outro_enabled: value })
  return settingsApi.setOutputBranding(value).then(
    settings => {
      finish('completed', { brand_outro_enabled: settings.enabled })
      return settings.enabled
    },
    error => {
      finish('failed', {}, error)
      throw error
    },
  )
}

export function OutputBrandingSwitch({ label, hint }: { label: string; hint: string }) {
  return <AppSwitchRow label={label} hint={hint} read={readOutputBranding} write={writeOutputBranding} />
}

export default function OutputBrandingSetting() {
  return <OutputBrandingSwitch
    label={t('브랜드 아웃트로 자동 추가')}
    hint={t('기본으로 켜져 있습니다. 자동 생성 영상과 편집 후 내보내기에 1.8초 AutoClip 애니메이션을 추가합니다. 꺼도 기존 영상은 변경되지 않습니다.')}
  />
}
