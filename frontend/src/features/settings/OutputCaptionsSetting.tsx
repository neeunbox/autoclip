import { settingsApi } from '../../services/api'
import { t } from '../../i18n'
import AppSwitchRow from './AppSwitchRow'

/** The one read/write of output-captions.json. The settings page and the main page both use it. */
export function readOutputCaptions(): Promise<boolean> {
  return settingsApi.getOutputCaptions().then(settings => settings.enabled)
}

export function writeOutputCaptions(enabled: boolean): Promise<boolean> {
  return settingsApi.setOutputCaptions(enabled).then(settings => settings.enabled)
}

export function OutputCaptionsSwitch({ label, hint }: { label: string; hint: string }) {
  return <AppSwitchRow label={label} hint={hint} read={readOutputCaptions} write={writeOutputCaptions} />
}

export default function OutputCaptionsSetting() {
  return <OutputCaptionsSwitch
    label={t('자동 완성본에 자막 넣기')}
    hint={t('기본값은 켜짐입니다. 끄면 새로 만드는 자동 완성본에는 자막을 넣지 않습니다. 제목은 표지에만 남고 영상에는 넣지 않습니다. 기존 프로젝트는 그대로이며, 한 클립은 편집에서 자막을 다시 켤 수 있습니다.')}
  />
}
