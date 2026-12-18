import { useState } from 'react'
import { Select, Switch } from 'antd'
import { getLocale, t } from '../../i18n'
import { pipInstallErrorText } from '../../utils/pipInstallError'
import { Btn, ProgressLine, Row, Segmented, StatusDot } from '../../ui'
import { CropPoint, Draft, FramingStatus, Scene, cropAt, frameModeAt, languages, shotIndexAt, subtitleStyles } from './types'
import { titlePresets, titleVersions, isArtworkStyle, titleDesignThumbnails } from './titlePresets'
import { isBuiltinTemplate } from './editingStyle'
import { resolveLocalizedCopy, useTemplateCatalog } from './templateCatalogClient'
import PackagingSettings from './PackagingSettings'

const ACCENT_DEFAULT: Record<string, string> = { comic: '#ffe52d', neon: '#ccff00', editorial: '#ff4826', pixel: '#ed327c', frosted: '#00e6dc' }

export interface FramingState {
  status?: FramingStatus
  /** Auto framing is running against the current scenes. */
  busy: boolean
  /** Set after a run: scenes with a track, shots found, and how many shots are shown whole. */
  result?: { framed: number; total: number; shots: number; fit: number }
  error?: string
}

export interface SilenceTrimState {
  busy: boolean
  result?: { removed_count: number; removed_sec: number }
  canUndo?: boolean
  error?: string
}

/**
 * Right-hand settings of the Studio editor as one column of setting rows (see DESIGN.md → Row).
 * Top to bottom: name → subtitles (whole clip) → audio → frame + speaker framing → opening title
 * (optional, folded) → text language → cover. Everything has a working default.
 */
export default function DraftSettingsPanel({ draft, patch, templateEditable, scene, currentTime, onShot, framing, onAutoFrame, onInstallFraming, onPortrait, silenceTrim, onTrimSilences, onUndoSilenceTrim, coverControl }: {
  draft: Draft
  templateEditable?: boolean
  patch: (changes: Partial<Draft>) => void
  /** Scene currently shown in the preview; the framing slider edits this one. */
  scene?: Scene
  currentTime: number
  /** Change the shot under the playhead (position or crop/fit). */
  onShot: (sceneId: string, changes: Partial<CropPoint>) => void
  framing: FramingState
  onAutoFrame: () => void
  onInstallFraming: () => void
  onPortrait: () => void
  silenceTrim?: SilenceTrimState
  onTrimSilences?: () => void
  onUndoSilenceTrim?: () => void
  coverControl?: React.ReactNode
}) {
  const [tab, setTab] = useState<'clip' | 'frame' | 'text'>('clip')
  const { installed } = useTemplateCatalog()
  const locale = getLocale()
  const showTemplate = templateEditable && draft.aspect === 'portrait'
  const designed = showTemplate && !!draft.html_template && draft.html_template !== 'classic'
  const artwork = isArtworkStyle(draft.title_style)
  const style = draft.title_style || 'plain'
  const cropping = draft.aspect !== 'original' && draft.layout === 'crop'
  const sceneCrop = cropAt(scene, currentTime, draft.crop_x ?? .5)
  const tracked = !!scene?.crop_track?.length
  const shotMode = frameModeAt(scene, currentTime)
  const shotIndex = shotIndexAt(scene, currentTime)
  const runtime = framing.status?.status
  return <aside className="studio-edit-panel">
    <div className="studio-panel-head">
      <h2>{t("완성본 설정")}</h2>
      {draft.aspect !== 'portrait' && <Btn size="sm" variant="text" onClick={onPortrait}>{t("세로형 한 번에")}</Btn>}
    </div>
    <div className="studio-panel-tabs">
      <Segmented
        size="sm"
        ariaLabel={t("완성본 설정")}
        value={tab}
        options={[
          { value: 'clip', label: t("studio.tab.clip") },
          { value: 'frame', label: t("studio.tab.frame") },
          { value: 'text', label: t("studio.tab.text") },
        ]}
        onChange={value => setTab(value as 'clip' | 'frame' | 'text')}
      />
    </div>
    <div className="studio-panel-body">
      <div className="ac-rows">
        {tab === 'clip' && <>
          <Row stack label={t("영상 이름")}>
            <input className="ac-input" aria-label={t("영상 이름")} maxLength={200} value={draft.title} onChange={e => patch({ title: e.target.value })} />
          </Row>
          {draft.original_audio && onTrimSilences && <Row stack label={t("무음 제거")} hint={
            silenceTrim?.busy ? t("긴 침묵 구간을 감지하는 중…")
            : silenceTrim?.error ? silenceTrim.error
            : silenceTrim?.result
              ? (silenceTrim.result.removed_count > 0
                ? t("긴 침묵 {{count}}곳을 잘라 {{sec}}초를 줄였습니다.", { count: silenceTrim.result.removed_count, sec: silenceTrim.result.removed_sec.toFixed(1) })
                : t("이미 간결한 클립이라 눈에 띄는 긴 침묵이 없습니다."))
            : t("긴 침묵과 공백을 자동으로 잘라내고 자연스러운 호흡과 자막 싱크를 유지합니다.")
          }>
            <div className="studio-actions">
              <Btn size="sm" loading={silenceTrim?.busy} disabled={silenceTrim?.busy} onClick={onTrimSilences}>{t("침묵 자동 제거")}</Btn>
              {silenceTrim?.canUndo && onUndoSilenceTrim && <Btn size="sm" variant="text" disabled={silenceTrim?.busy} onClick={onUndoSilenceTrim}>{t("원래대로")}</Btn>}
            </div>
          </Row>}
          <Row label={t("원본 오디오")} hint={t("끄면 완성본이 무음이 됩니다.")}>
            <Switch size="small" checked={draft.original_audio} onChange={value => patch({ original_audio: value })} />
          </Row>
          <Row label={t("커버")}>
            {coverControl ?? t("내보낼 때 자동 생성")}
          </Row>
        </>}

        {tab === 'frame' && <>
          {showTemplate && <Row label={t('editing_style.title')}>
            <Select aria-label={t('editing_style.title')} value={draft.html_template || 'classic'}
              options={installed.map(item => ({
                value: item.id,
                label: isBuiltinTemplate(item.id) ? t(`editing_style.${item.id}.name`) : resolveLocalizedCopy(item.name, locale, item.id),
              }))}
              onChange={html_template => patch({ html_template })} />
          </Row>}
          <Row label={t("화면 비율")}>
            <Segmented size="sm" ariaLabel={t("화면 비율")} value={draft.aspect}
              options={[{ value: 'original', label: t("원본 화면 비율") }, { value: 'portrait', label: '9:16' }, { value: 'landscape', label: '16:9' }]}
              onChange={value => patch({ aspect: value, ...(value === 'portrait' ? { layout: 'crop' as const } : {}) })} />
          </Row>
          {draft.aspect !== 'original' && <Row label={t("构图")} hint={cropping ? t("주체가 화면을 채우며 말하는 사람에 자동으로 맞춥니다.") : t("전체 화면을 유지하고 양옆은 여백 또는 흐린 배경으로 채웁니다.")}>
            <Segmented size="sm" ariaLabel={t("构图")} value={draft.layout}
              options={[{ value: 'crop', label: t("채우기") }, { value: 'blur', label: t("흐린 배경") }, { value: 'fit', label: t("여백") }]}
              onChange={value => patch({ layout: value })} />
          </Row>}
          {cropping && <Row stack label={t("取景")} hint={
            runtime === 'not_installed' ? t("처음 사용 시 인물 인식 구성 요소(약 {{size}} MB)를 다운로드합니다. 이후 샷마다 말하는 사람에 맞춰 자동으로 구도를 잡고, 인물이 없는 화면(인용 카드, 슬라이드)은 전체를 표시합니다.", { size: framing.status?.size_mb ?? 45 })
            : runtime === 'installing' ? (framing.status?.message || t("인물 인식 구성 요소를 다운로드하는 중…"))
            : framing.busy ? t("샷별로 인물 위치를 인식하는 중…")
            : framing.error ? framing.error
            : framing.result ? (framing.result.framed ? t("{{shots}}개 샷을 자동으로 구도를 잡았고, 인물이 없는 {{fit}}개 샷은 전체 표시로 바꿨습니다. 특정 샷까지 재생하면 개별로 조정할 수 있습니다.", framing.result) : t("인물을 인식하지 못했습니다. 구도를 직접 조정하세요."))
            : tracked ? t("샷별로 말하는 사람을 따라 구도를 잡습니다. 특정 샷까지 재생하면 개별로 조정할 수 있습니다.")
            : t("드래그해서 현재 장면의 구도를 조정합니다.")}>
            {runtime === 'not_installed' && <Btn size="sm" onClick={onInstallFraming}>{t("다운로드 후 자동 구도")}</Btn>}
            {runtime === 'installing' && <ProgressLine percent={framing.status?.progress ?? 5} />}
            {runtime === 'error' && <StatusDot tone="error" label={pipInstallErrorText(t, framing.status)} />}
            {runtime === 'error' && <Btn size="sm" onClick={onInstallFraming}>{t("다시 설치")}</Btn>}
            {runtime === 'installed' && !framing.busy && <Btn size="sm" onClick={onAutoFrame}>{framing.result ? t("다시 자동 구도") : t("자동 구도")}</Btn>}
            {scene && <div className="studio-shot-controls">
              {tracked && <span className="studio-muted ac-mono">{t("샷 {{n}}/{{total}}", { n: shotIndex + 1, total: scene.crop_track!.length })}</span>}
              <Segmented size="sm" ariaLabel={t("이 샷의 표시 방식")} value={shotMode} disabled={framing.busy}
                options={[{ value: 'crop', label: t("인물 맞춤") }, { value: 'fit', label: t("전체 화면") }]}
                onChange={value => onShot(scene.id, { mode: value })} />
            </div>}
            <input aria-label={t("구도 위치")} type="range" min="0" max="1" step=".01" value={sceneCrop} disabled={framing.busy || shotMode === 'fit'}
              onChange={e => scene ? onShot(scene.id, { crop_x: Number(e.target.value) }) : patch({ crop_x: Number(e.target.value) })} />
          </Row>}
        </>}

        {tab === 'text' && <>
          {!draft.packaging && <Row label={t("자막")} hint={t("자막을 영상에 표시하고 전체를 같은 스타일로 맞춥니다.")}>
            <Switch size="small" checked={draft.subtitles} onChange={value => patch({ subtitles: value })} />
          </Row>}
          {!draft.packaging && !designed && draft.subtitles && <Row stack label={t("자막 스타일")}>
            <div className="studio-tiles" role="radiogroup" aria-label={t("자막 스타일")}>
              {subtitleStyles.map(preset => <button type="button" key={preset.value} className="studio-tile" role="radio" aria-checked={(draft.subtitle_style || 'clean') === preset.value} onClick={() => patch({ subtitle_style: preset.value })}>
                <span className="studio-tile-sample"><span className={`studio-caption studio-caption--${preset.value}`}>{t("자막 미리보기")}</span></span>
                <span className="studio-tile-label">{t(preset.label)}</span>
              </button>)}
            </div>
          </Row>}

          {draft.packaging ? <PackagingSettings draft={draft} patch={patch} /> : !designed && <details className="ac-disclosure" open={!!draft.hook.trim() || undefined}>
            <summary>{t("오프닝 문구(선택)")}</summary>
            <Row stack label={t("오프닝 문구")} hint={t("첫 장면에 최대 4초간 큰 글자를 표시합니다. 게임·홍보 콘텐츠에 적합하며, 인터뷰·해설은 비워 두세요.")}>
              <textarea className="ac-input ac-textarea" style={{ minHeight: 56 }} aria-label={t("오프닝 제목 문구")} maxLength={120} value={draft.hook} placeholder={t("예: 질문 하나, 또는 한 줄 결론")} onChange={e => patch({ hook: e.target.value })} />
            </Row>
            {!!draft.hook.trim() && <>
              <Row stack label={t("제목 스타일")} hint={t("썸네일은 디자인 참고용입니다. 실제 문구는 왼쪽 미리보기에서 확인하세요.")}>
                <div className="studio-tiles studio-tiles--3" role="radiogroup" aria-label={t("제목 스타일")}>
                  {titlePresets.map(preset => <button type="button" key={preset.value} className="studio-tile" role="radio" aria-checked={style === preset.value}
                    onClick={() => patch({ title_style: preset.value, title_template_version: isArtworkStyle(preset.value) ? 6 : 1, title_accent: null })}>
                    {titleDesignThumbnails[preset.value]
                      ? <img className="studio-tile-image" src={titleDesignThumbnails[preset.value]} alt="" width={360} height={240} />
                      : <span className="studio-tile-sample studio-tile-sample--center"><span className={`studio-hook studio-hook--${preset.value}`}>{t("片头")}</span></span>}
                    <span className="studio-tile-label">{t(preset.label)}</span>
                  </button>)}
                </div>
              </Row>
              {artwork && <details className="ac-disclosure">
                <summary>{t("텍스트 스타일 조정")}</summary>
                <Row label={t("스타일 버전")}>
                  <Select aria-label={t("스타일 버전")} size="small" style={{ width: 160 }} value={draft.title_template_version ?? 1}
                    options={titleVersions(draft.title_style).map(v => ({ value: v.value, label: t(v.label) }))}
                    onChange={value => patch({ title_template_version: value as Draft['title_template_version'] })} />
                </Row>
                <Row label={t("강조색")}>
                  <input type="color" aria-label={t("제목 강조색")} value={draft.title_accent || ACCENT_DEFAULT[style] || '#dfff00'} onChange={e => patch({ title_accent: e.target.value })} />
                </Row>
                <Row stack label={t("텍스트 크기")}>
                  <input type="range" aria-label={t("텍스트 크기")} min=".75" max="1.2" step=".05" value={draft.title_scale ?? 1} onChange={e => patch({ title_scale: Number(e.target.value) })} />
                </Row>
                <Row stack label={t("텍스트 위치")}>
                  <input type="range" aria-label={t("텍스트 위치")} min=".06" max=".70" step=".01" value={draft.title_y ?? .12} onChange={e => patch({ title_y: Number(e.target.value) })} />
                </Row>
                {!['pixel', 'frosted'].includes(style) && <Row label={t("등장 애니메이션")} hint={t("번역과 애니메이션은 렌더링 결과 기준이며, 수동 줄바꿈을 지원합니다.")}>
                  <Switch size="small" checked={draft.title_motion ?? true} onChange={value => patch({ title_motion: value })} />
                </Row>}
              </details>}
            </>}
          </details>}

          {!draft.packaging && <Row label={t("텍스트 언어")} hint={t("언어를 선택하면 렌더링할 때 오프닝 제목과 자막을 번역합니다.")}>
            <Select aria-label={t("텍스트 언어")} size="small" style={{ width: 140 }} value={draft.language}
              options={languages.map(l => ({ value: l.value, label: l.value === 'source' ? t('원래 언어') : l.label }))}
              onChange={value => patch({ language: value as Draft['language'] })} />
          </Row>}
        </>}
      </div>
    </div>
  </aside>
}
