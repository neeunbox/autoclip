import { useRef, useState } from 'react'
import { Input, Switch } from 'antd'
import { t } from '../../i18n'
import { Btn, Dialog, Row } from '../../ui'
import { beginExperience } from '../../analytics/experience'
import { modelSettingsApi } from './modelSettingsApi'
import CustomRequestOptions from './CustomRequestOptions'
import { requestOptionsIssue } from './requestOptions'
import {
  MODEL_TYPES,
  addManualModel,
  draftIssue,
  draftUrlIssue,
  editModel,
  emptyDraft,
  mergeFetched,
  normalizedDraftUrl,
  toggleModel,
  toConnection,
  visibleModels,
  type CustomModelOffer,
  type CustomProviderDraft,
  type ModelType,
} from './customProvider'

const TYPE_LABEL: Record<ModelType, string> = {
  language: '언어',
  asr: '음성 인식',
  tts: '음성 합성',
  image: '이미지 생성',
  music: '음악',
  video: '영상',
}

const ISSUE_COPY = {
  name: '서비스 이름을 입력하세요',
  url: 'API 엔드포인트를 입력하세요',
  models: '모델을 하나 이상 켜세요',
  model_id: '모델 ID를 입력하세요',
  duplicate: '그 모델 ID는 이미 목록에 있습니다.',
  request_options: '요청 설정이 잘못되었습니다. JSON과 예약 필드를 확인하세요.',
} as const

/**
 * Add an OpenAI-compatible provider. Fetch /models or type an id; no paste-from-buffer control.
 */
export default function AddCustomProviderDialog({
  open,
  onClose,
  onSubmit,
  onAuto,
}: {
  open: boolean
  onClose: () => void
  onAuto: (draft: CustomProviderDraft) => Promise<{ ok: boolean; error?: string }>
  onSubmit: (draft: CustomProviderDraft) => void
}) {
  const [draft, setDraft] = useState(emptyDraft)
  const [search, setSearch] = useState('')
  const [manualId, setManualId] = useState('')
  const [fetching, setFetching] = useState(false)
  const [fetched, setFetched] = useState(false)
  const [fetchFailed, setFetchFailed] = useState(false)
  const [note, setNote] = useState('')
  const fetchGen = useRef(0)

  const [matching, setMatching] = useState(false)
  const matchingRef = useRef(false)
  const reset = () => {
    fetchGen.current += 1
    setDraft(emptyDraft())
    setSearch('')
    setManualId('')
    setFetching(false)
    setFetched(false)
    setFetchFailed(false)
    setNote('')
  }
  const close = () => { if (!matchingRef.current) { reset(); onClose() } }

  const editCredentials = (patch: Partial<CustomProviderDraft>) => {
    if (!Object.entries(patch).some(([key, value]) => draft[key as keyof typeof patch] !== value)) return
    fetchGen.current += 1
    setFetching(false)
    setFetched(false)
    setFetchFailed(false)
    setNote('')
    setDraft(current => ({ ...current, ...patch }))
  }

  const fetchModels = async () => {
    if (requestOptionsIssue(draft)) {
      setNote(t(ISSUE_COPY.request_options))
      return
    }
    if (draftUrlIssue(draft.base_url)) {
      setNote(t(ISSUE_COPY.url))
      return
    }
    const gen = ++fetchGen.current
    setFetching(true)
    setFetchFailed(false)
    setNote('')
    const finish = beginExperience('model_discovery', { placement: 'settings_model', provider: 'compatible', trigger: 'manual' })
    try {
      const normalizedUrl = normalizedDraftUrl(draft.base_url)
      let fallbackName = 'custom'
      try { fallbackName = new URL(normalizedUrl).hostname || 'custom' } catch { fallbackName = 'custom' }
      const result = await modelSettingsApi.fetchList(toConnection({
        ...draft,
        name: draft.name.trim() || fallbackName,
        models: draft.models,
      }))
      if (gen !== fetchGen.current) return
      if (result.ok || result.success) {
        const source = 'live'
        finish('completed', { source, preview: false, result_count: result.models.length })
        setDraft(current => mergeFetched(current, result.models))
        setFetched(true)
        setFetchFailed(false)
      } else {
        finish('failed', {}, { response: { status: 0 } })
        setFetchFailed(true)
      }
    } catch {
      if (gen !== fetchGen.current) return
      finish('failed', {}, { response: { status: 0 } })
      setFetchFailed(true)
    } finally {
      if (gen === fetchGen.current) setFetching(false)
    }
  }

  const addManual = () => {
    const result = addManualModel(draft, manualId)
    if (result.issue) { setNote(t(ISSUE_COPY[result.issue])); return }
    setDraft(result.draft)
    setManualId('')
    setNote('')
  }

  const submit = () => {
    const issue = draftIssue(draft)
    if (issue) { setNote(t(ISSUE_COPY[issue])); return }
    onSubmit({ ...draft, base_url: normalizedDraftUrl(draft.base_url), api_key: draft.api_key.trim(), name: draft.name.trim() })
    reset()
  }

  const auto = async () => {
    if (matchingRef.current || draftUrlIssue(draft.base_url)) return
    matchingRef.current = true
    setMatching(true)
    setNote('')
    try {
      const result = await onAuto({
        ...draft, name: draft.name.trim() || new URL(normalizedDraftUrl(draft.base_url)).hostname, models: [],
      })
      if (result.ok) reset()
      else setNote(result.error || t('저장하지 못했습니다. 다시 시도하세요.'))
    } finally { matchingRef.current = false; setMatching(false) }
  }

  const models = visibleModels(draft, search)
  const issue = draftIssue(draft)

  return <Dialog open={open} onClose={close} title={t('사용자 지정 서비스 추가')}
    description={t('이 제공업체가 지원하는 편집, 화면 분석, 음성 인식, 표지 모델을 설정합니다. 클라우드 음성 인식 시 오디오가 이 제공업체로 전송됩니다.')}
    footer={<div className="ac-setup-foot">
      <Btn size="sm" onClick={close}>{t('취소')}</Btn>
      <Btn variant="cta" size="sm" disabled={!!draftUrlIssue(draft.base_url) || fetching} loading={matching} onClick={() => void auto()}>{t('모델 자동 설정')}</Btn>
    </div>}>
    <fieldset className="ac-model-fields ac-custom-dialog ac-rows" disabled={matching}>
      <Row wide stack label={t('API 엔드포인트')} hint={t('OpenAI 호환')}>
        <input className="ac-input" aria-label={t('API 엔드포인트')} value={draft.base_url}
          placeholder="https://example.com/v1"
          onChange={e => editCredentials({ base_url: e.target.value })}
          onBlur={() => editCredentials({ base_url: normalizedDraftUrl(draft.base_url) || draft.base_url })} />
      </Row>
      <Row wide stack label={t('서비스 키(API Key)')} hint={t('API 키는 이 기기에만 저장됩니다')}>
        <Input.Password aria-label="API Key" autoComplete="new-password" value={draft.api_key}
          placeholder={t('sk-… (자체 호스팅은 선택)')}
          onChange={e => editCredentials({ api_key: e.target.value })}
          onBlur={e => editCredentials({ api_key: e.target.value.trim() })} />
      </Row>
      <CustomRequestOptions value={draft} onEdit={editCredentials} />
      <Row wide stack label={t('서비스 이름')}>
        <input className="ac-input" aria-label={t('서비스 이름')} value={draft.name}
          placeholder={t('선택 사항')}
          onChange={e => setDraft({ ...draft, name: e.target.value })} />
      </Row>
      <details className="studio-details"><summary>{t('모델 직접 선택')}</summary>
      <div className="ac-custom-toolbar">
        <Btn size="sm" loading={fetching} disabled={fetching} onClick={() => void fetchModels()}>{t('모델 목록 가져오기')}</Btn>
        <input className="ac-input" aria-label={t('모델 검색')} value={search} placeholder={t('모델 검색')}
          onChange={e => setSearch(e.target.value)} />
      </div>
      <div className="ac-custom-manual">
        <input className="ac-input" aria-label={t('모델 ID')} value={manualId} placeholder={t('모델 ID')}
          onChange={e => setManualId(e.target.value)}
          onKeyDown={e => { if (e.key === 'Enter') { e.preventDefault(); addManual() } }} />
        <Btn size="sm" onClick={addManual}>{t('모델 ID 추가')}</Btn>
      </div>
      {fetchFailed && <div className="ac-empty"><b>{t('모델 목록을 가져오지 못했습니다. 엔드포인트와 키를 확인한 뒤 다시 시도하거나 모델 ID를 직접 추가하세요.')}</b></div>}
      {!fetchFailed && !models.length && <div className="ac-empty"><b>{fetched || draft.models.length ? t('맞는 모델이 없습니다.') : t('아직 모델이 없습니다. 목록을 가져오거나 모델 ID를 직접 추가하세요.')}</b></div>}
      {!!models.length && <ul className="ac-custom-models">
        {models.map(model => <ModelRow key={model.id} model={model}
          onToggle={enabled => setDraft(current => toggleModel(current, model.id, enabled))}
          onEdit={patch => setDraft(current => editModel(current, model.id, patch))} />)}
      </ul>}
      <Btn size="sm" disabled={!!issue || fetching} onClick={submit}>{t('서비스 추가')}</Btn>
      </details>
      {note && <p className="ac-note" role="alert">{note}</p>}
    </fieldset>
  </Dialog>
}

function ModelRow({ model, onToggle, onEdit }: {
  model: CustomModelOffer
  onToggle: (enabled: boolean) => void
  onEdit: (patch: Partial<CustomModelOffer>) => void
}) {
  const type = model.types[0] || 'language'
  return <li className="ac-custom-model" data-enabled={model.enabled ? 'true' : 'false'}>
    <label className="ac-custom-model-head">
      <input type="checkbox" checked={model.enabled} onChange={e => onToggle(e.target.checked)} />
      <span>
        <b>{model.display_name || model.id}</b>
        {model.display_name && <small className="ac-mono">{model.id}</small>}
      </span>
    </label>
    {model.enabled && <div className="ac-custom-model-edit">
      <Row wide label={t('표시 이름')}>
        <input className="ac-input" aria-label={t('표시 이름')} value={model.display_name}
          placeholder={model.id} onChange={e => onEdit({ display_name: e.target.value })} />
      </Row>
      <Row wide label={t('모델 유형')}>
        <div className="ac-choice-list ac-choice-list--wrap" role="radiogroup" aria-label={t('모델 유형')}>
          {MODEL_TYPES.map(value => (
            <button key={value} type="button" role="radio" className="ac-choice ac-choice--sm"
              aria-checked={type === value} onClick={() => onEdit({ types: [value] })}>
              {t(TYPE_LABEL[value])}
            </button>
          ))}
        </div>
      </Row>
      <Row label={t('멀티모달 시각')} hint={type === 'language' ? undefined : t('시각은 언어 모델에서만 켤 수 있습니다.')}>
        <Switch checked={model.vision} disabled={type !== 'language'} onChange={vision => onEdit({ vision })} />
      </Row>
    </div>}
  </li>
}
