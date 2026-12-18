import { useSyncExternalStore } from 'react'
import { t } from '../../i18n'
import { Row, Section } from '../../ui'
import {
  FLAG_DEFAULTS, FLAG_NAMES, FLAG_SPEC, flagOverride, setFlagOverride, subscribeFlags,
  type FlagName, type FlagValue,
} from '../../analytics/flags'

const LABELS: Record<FlagName, string> = {
  autoclip_safe_mode: '새 기능 모두 끄기',
  remember_platforms: '마지막으로 고른 플랫폼 기억',
  one_click_paste_start: '링크를 붙여 넣으면 제작 시작',
  link_import_without_whisper: '링크 가져오기는 로컬 전사를 기다리지 않음',
  notify_on_done: '완성되면 알림',
  publish_pack_v2: '문구를 복사하고 영상과 커버 저장',
  render_top_first: '점수가 높은 클립부터 렌더',
  clip_reasons: '카드에 선택한 이유 표시',
  hide_legacy_entrypoints: '이전 제작 입구 숨기기',
  import_drop_zone: '홈에 가운데 놓기 영역 사용',
  track_overrides: '자동 결정을 바꾼 기록',
  qa_gate_blocking: '완성본 품질 검사',
  pkg_templates_v1: 'editing_style.flag_templates',
  pkg_template_picker_visual: 'editing_style.flag_visual',
  studio_template_cloner_v1: 'editing_style.clone.title',
  mcp_v2_tools: 'MCP 새 도구(작업 취소, 편집 스타일 목록)',
  chatgpt_subscription_v1: 'settings.providers.chatgpt_subscription.name',
  studio_workbench_v2: 'studio.workbench.open_workbench',
  studio_nle_export_v1: 'studio.nle.modeNle',
  studio_hook_studio_v1: 'studio.hook.title',
  studio_motion_spec_v3: 'Motion Spec v3 모션 엔진',
  studio_auto_edit_v1: 'studio.autoEdit.title',
  studio_motion_custom_scene_v1: 'Motion Spec v3 생성형 미세 모션 샌드박스',
  studio_labs_visible: 'settings.labs.title',
  studio_one_click_launcher_v1: '원클릭 단일 박스 런처',
}

const VARIANT_LABELS: Record<string, string> = {
  button: '현재 버튼 유지',
  autostart: '붙여 넣은 뒤 자동 시작',
  separate: '복사와 내보내기 분리',
  combined: '한 동작으로 합치기',
  limit10: '상위 10개를 자동 렌더',
  top3: '상위 3개를 자동 렌더',
  off: '닫기',
  shadow: '기록만 하고 막지 않음',
  block: '차단(지금은 기록만)',
}

function choice(override: FlagValue | null): string {
  if (override === null) return ''
  return String(override)
}

/** The panel is a developer tool. `vite build` sets DEV to false, so release builds omit it. */
export function flagOverridesVisible(): boolean {
  return import.meta.env.DEV === true
}

/** Local overrides for internal checks. Remote flags are never requested from here. */
export default function FlagOverrides() {
  useSyncExternalStore(subscribeFlags, () => FLAG_NAMES.map(name => String(flagOverride(name))).join('|'), () => '')
  if (!flagOverridesVisible()) return null
  return <Section title={t('실험 기능')} description={t('이 컴퓨터에서만 기능 스위치를 덮어씁니다. 익명 사용 통계를 끄면 스위치 요청을 보내지 않고, 덮어쓰지 않은 기능은 꺼진 채로 둡니다.')}>
    <div className="ac-rows">
      {FLAG_NAMES.map(name => {
        const spec = FLAG_SPEC[name]
        const override = flagOverride(name)
        const options = spec.kind === 'boolean'
          ? [{ value: 'true', label: t('开启') }, { value: 'false', label: t('닫기') }]
          : spec.variants.map(value => ({ value, label: t(VARIANT_LABELS[value] || value) }))
        return <Row key={name} label={t(LABELS[name])} hint={name}>
          <select className="ac-input ac-flag-select" aria-label={t(LABELS[name])} value={choice(override)} onChange={event => {
            const next = event.target.value
            if (!next) setFlagOverride(name, null)
            else if (spec.kind === 'boolean') setFlagOverride(name, next === 'true')
            else setFlagOverride(name, next)
          }}>
            <option value="">{t('기본값 따르기')} · {spec.kind === 'boolean' ? (FLAG_DEFAULTS[name] ? t('开启') : t('닫기')) : t(VARIANT_LABELS[String(FLAG_DEFAULTS[name])] || String(FLAG_DEFAULTS[name]))}</option>
            {options.map(option => <option key={option.value} value={option.value}>{option.label}</option>)}
          </select>
        </Row>
      })}
    </div>
  </Section>
}
