import { useRef, useState } from 'react'
import { Input, Select } from 'antd'
import { t } from '../../i18n'
import { Btn, Dialog, Icon, Row } from '../../ui'
import { headerEntriesText, parseHeaderEntries, requestOptionsIssue, type CustomRequestDraft, type HeaderEntry, type ReasoningEffort } from './requestOptions'

const EFFORTS: ReasoningEffort[] = ['none', 'minimal', 'low', 'medium', 'high', 'xhigh']
const LABELS = { none: '추론 없음', minimal: '최소', low: '低', medium: '中', high: '높음', xhigh: '매우 높음' }
const COMMON_HEADERS = ['User-Agent', 'X-Client-Name', 'X-Title']
type Props = { value: CustomRequestDraft; onEdit: (patch: Partial<CustomRequestDraft>) => void }
const headerText = (value: CustomRequestDraft) => value._http_headers_text ?? (value.http_headers ? JSON.stringify(value.http_headers) : '')

/** Secret headers remain opaque after saving; only locally entered values are editable. */
export default function CustomRequestOptions({ value, onEdit }: Props) {
  const [open, setOpen] = useState(false)
  const issue = requestOptionsIssue(value)
  return <div className="ac-custom-request-options">
    <div className="ac-request-launcher">
      <Btn size="sm" onClick={() => setOpen(true)}>{t('고급 요청 설정')}</Btn>
      <span className="ac-request-summary">{value.has_http_headers && !headerText(value).trim() ? t('저장된 요청 헤더 유지') : t('헤더, 추론 강도 및 추가 매개변수')}</span>
    </div>
    {issue && <p className="ac-note ac-note--error" role="alert">{t('요청 설정이 잘못되었습니다. JSON과 예약 필드를 확인하세요.')}</p>}
    {open && <Dialog open onClose={() => setOpen(false)} className="ac-request-dialog" title={t('고급 요청 설정')}
      footer={<Btn size="sm" variant="cta" onClick={() => setOpen(false)}>{t('完成')}</Btn>}>
      <Btn className="ac-request-close" size="sm" variant="text" onClick={() => setOpen(false)}>{t('닫기')}</Btn>
      <HeaderEditor value={value} onEdit={onEdit} />
      <div className="ac-request-generation">
        <Row wide stack label={t('추론 강도')} hint={t('기본적으로 reasoning_effort는 전송되지 않습니다. 지원되는 값은 공급자에 따라 다릅니다.')}>
          <select className="ac-input" aria-label={t('추론 강도')} value={value.reasoning_effort || ''}
            onChange={e => onEdit({ reasoning_effort: (e.target.value || null) as ReasoningEffort | null })}>
            <option value="">{t('공급자 기본값')}</option>
            {EFFORTS.map(effort => <option key={effort} value={effort}>{t(LABELS[effort])}</option>)}
          </select>
        </Row>
        <Row wide stack label={t('추가 요청 매개변수(JSON)')} hint={t('공급자가 지원하는 JSON 객체를 입력하세요. 모델, 메시지, 스트리밍 설정 및 토큰 한도는 덮어쓸 수 없습니다.')}>
          <textarea className="ac-input ac-textarea ac-input--mono" aria-label={t('추가 요청 매개변수(JSON)')}
            value={value._extra_body_text ?? (Object.keys(value.extra_body || {}).length ? JSON.stringify(value.extra_body) : '')}
            placeholder='{"thinking": {"type": "enabled"}}'
            onChange={e => onEdit({ _extra_body_text: e.target.value })} />
        </Row>
        {issue === 'body' && <p className="ac-note ac-note--error" role="alert">{t('요청 설정이 잘못되었습니다. JSON과 예약 필드를 확인하세요.')}</p>}
      </div>
    </Dialog>}
  </div>
}

export function HeaderEditor({ value, onEdit }: Props) {
  const text = headerText(value)
  const nextId = useRef(0)
  const row = (entry: HeaderEntry) => ({ ...entry, id: nextId.current++ })
  const [rows, setRows] = useState<Array<HeaderEntry & { id: number }>>(() => {
    try { const entries = text.trim() ? parseHeaderEntries(text) : []; return (entries.length ? entries : [{ name: '', value: '' }, { name: '', value: '' }]).map(row) }
    catch { return [{ name: '', value: '' }, { name: '', value: '' }].map(row) }
  })
  const [importing, setImporting] = useState(false)
  const [importText, setImportText] = useState('')
  const [feedback, setFeedback] = useState('')
  const invalid = requestOptionsIssue({ _http_headers_text: text }) === 'headers'
  let imported: HeaderEntry[] | null = null
  try { imported = parseHeaderEntries(importText) } catch { /* Import accepts objects, not the API's null/preserve sentinel. */ }
  const importInvalid = imported === null || requestOptionsIssue({ _http_headers_text: importText }) === 'headers'
  const copyable = !!text.trim() && !invalid && rows.some(row => row.name || row.value)
  const names = new Set(rows.map(row => row.name.toLowerCase()))

  const update = (next: typeof rows) => {
    setRows(next)
    setFeedback('')
    const filled = next.filter(row => row.name || row.value)
    // Deleting untouched placeholders must not clear opaque saved credentials.
    const empty = text.trim() || rows.some(row => row.name || row.value) ? '{}' : ''
    onEdit({ _http_headers_text: filled.length ? headerEntriesText(filled) : empty })
  }
  const edit = (index: number, patch: Partial<HeaderEntry>) => update(rows.map((row, i) => i === index ? { ...row, ...patch } : row))
  const importHeaders = () => {
    if (importInvalid || imported === null) return
    const entries = imported
    setRows(entries.map(row))
    onEdit({ _http_headers_text: headerEntriesText(entries) })
    setImportText('')
    setImporting(false)
    setFeedback('')
  }
  const copy = async () => {
    if (!copyable) return
    try {
      await navigator.clipboard.writeText(headerEntriesText(parseHeaderEntries(text)))
      setFeedback(t('헤더 JSON을 복사했습니다'))
    } catch { setFeedback(t('복사할 수 없습니다. 브라우저 클립보드 권한을 확인하세요.')) }
  }
  const clear = () => { setRows([]); setFeedback(''); onEdit({ _http_headers_text: '{}' }) }

  return <section className="ac-request-headers" aria-label={t('요청 헤더')}>
    <div className="ac-request-toolbar">
      <h4>{t('요청 헤더')}</h4>
      <div className="ac-request-actions">
        <Select className="ac-request-common" popupClassName="ac-request-common-menu" aria-label={t('자주 쓰는 헤더 추가')} value={null} placeholder={t('자주 쓰는 헤더 추가')}
          options={COMMON_HEADERS.map(name => ({ value: name, label: name, disabled: names.has(name.toLowerCase()) }))}
          onChange={(name: string) => { if (!names.has(name.toLowerCase())) update([...rows, row({ name, value: '' })]) }} />
        <Btn size="sm" variant="text" onClick={() => { setImporting(!importing); setImportText('') }}>{t('JSON 가져오기')}</Btn>
        <Btn size="sm" variant="text" disabled={!copyable} onClick={() => void copy()}
          title={t('이번에 입력한 헤더만 복사하며 저장된 비밀 값은 포함하지 않습니다.')}>
          <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5" aria-hidden="true"><rect x="8" y="8" width="12" height="12" rx="2" /><path d="M16 8V4H4v12h4" /></svg>
          {t('헤더 JSON 복사')}
        </Btn>
      </div>
    </div>
    {value.has_http_headers && <div className="ac-request-saved">
      <p>{t('저장된 헤더는 반환되지 않습니다. 새 입력은 저장된 전체 헤더를 바꿉니다.')}</p>
      <Btn size="sm" variant="text" onClick={clear}>{t('HTTP 헤더 삭제')}</Btn>
    </div>}
    {importing && <div className="ac-request-import">
      <Input.Password aria-label={t('HTTP Headers（JSON）')} autoComplete="new-password" value={importText}
        placeholder='{"X-Client-Name": "AutoClip"}' status={importText && importInvalid ? 'error' : undefined}
        onChange={e => setImportText(e.target.value)} />
      <div className="ac-request-import-actions">
        <Btn size="sm" variant="text" onClick={() => { setImporting(false); setImportText('') }}>{t('가져오기 취소')}</Btn>
        <Btn size="sm" disabled={importInvalid} onClick={importHeaders}>{t('가져와서 바꾸기')}</Btn>
      </div>
      {importText && importInvalid && <p className="ac-note ac-note--error" role="alert">{t('헤더 형식이 잘못되었습니다. 중복되지 않는 이름과 문자열 값을 입력하세요.')}</p>}
    </div>}
    <div className="ac-request-header-list">
      {rows.map((row, index) => <div className="ac-request-header-row" key={row.id}>
        <input className="ac-input" aria-label={`${t('헤더 이름')} ${index + 1}`} placeholder={t('이름')}
          spellCheck={false} autoComplete="off" value={row.name} aria-invalid={invalid || undefined}
          onChange={e => edit(index, { name: e.target.value })} />
        <Input.Password aria-label={`${t('헤더 값')} ${index + 1}`} autoComplete="new-password" placeholder={t('값')}
          value={row.value} status={invalid ? 'error' : undefined} onChange={e => edit(index, { value: e.target.value })} />
        <Btn size="sm" variant="text" className="ac-request-delete" aria-label={`${t('헤더 삭제')} ${index + 1}`}
          onClick={() => update(rows.filter((_, i) => i !== index))}><Icon.Close size={16} /></Btn>
      </div>)}
    </div>
    <Btn className="ac-request-add" size="sm" onClick={() => update([...rows, row({ name: '', value: '' })])}><Icon.Plus size={15} />{t('헤더 추가')}</Btn>
    {invalid && <p className="ac-note ac-note--error" role="alert">{t('헤더 형식이 잘못되었습니다. 중복되지 않는 이름과 문자열 값을 입력하세요.')}</p>}
    {feedback && <p className="ac-request-feedback" role="status">{feedback}</p>}
  </section>
}
