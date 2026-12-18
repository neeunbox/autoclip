import { useState } from 'react'
import { t } from '../../i18n'
import { Btn, Dialog } from '../../ui'
import { OUTPUT_ISSUE_TAGS, trackOutputRating, trackOutputShare, type OutputIssueTag, type VariantProperties } from '../../analytics/studio'
import { submitFeedback } from '../../analytics/feedback'
import { openExternalLink } from '../../utils/externalLinks'
import { markStarPrompted, REPO_URL, USE_CASE_URL } from './outputShare'

type Rating = 'ready' | 'needs_edit' | 'unusable'
type Trigger = 'card_dislike' | 'post_download' | 'star_prompt'

const ISSUE_LABELS: Record<OutputIssueTag, string> = {
  text_overlap: '자막/제목 겹침',
  cover_text: '썸네일 문구 오류',
  bad_crop: '화면 크롭/구도 어색함',
  bad_selection: '클립 구간 선택 아쉬움',
  audio_sync: '자막/음성 싱크 문제',
}

/**
 * Light output feedback attached to a completed result card.
 * - `post_download`: three-level rating; selecting `needs_edit` / `unusable` opens bad-case tags.
 * - `card_dislike`: directly opens bad-case tags + optional one-line note without requiring download.
 */
export default function OutputFeedback({
  projectId,
  variant,
  trigger = 'post_download',
  onSubmitted,
  onDone,
}: {
  projectId: string
  variant: VariantProperties
  trigger?: Trigger
  onSubmitted?: () => void
  onDone: () => void
}) {
  const [step, setStep] = useState<'rate' | 'tags' | 'done' | 'star'>(
    trigger === 'card_dislike' ? 'tags' : trigger === 'star_prompt' ? 'star' : 'rate',
  )
  const [rating, setRating] = useState<Rating>(trigger === 'card_dislike' ? 'unusable' : 'ready')
  const [selected, setSelected] = useState<OutputIssueTag[]>([])
  const [note, setNote] = useState('')
  const [submitting, setSubmitting] = useState(false)

  const openGitHubStar = () => {
    markStarPrompted(true)
    trackOutputShare(projectId, { share_target: 'github_star', ...variant })
    void openExternalLink(REPO_URL)
    onDone()
  }

  const toggleTag = (tag: OutputIssueTag) => {
    setSelected(prev => (prev.includes(tag) ? prev.filter(item => item !== tag) : [...prev, tag]))
  }

  const chooseRating = (value: Rating) => {
    setRating(value)
    if (value === 'ready') {
      trackOutputRating(projectId, { output_rating: value, rating_trigger: trigger === 'star_prompt' ? 'post_download' : trigger, ...variant })
      setStep('done')
      onSubmitted?.()
      return
    }
    setStep('tags')
  }

  const submitTags = async () => {
    if (submitting) return
    setSubmitting(true)
    try {
      trackOutputRating(projectId, {
        output_rating: rating,
        rating_trigger: trigger === 'star_prompt' ? 'post_download' : trigger,
        ...(selected.length ? { issue_tags: selected } : {}),
        ...variant,
      })
      const trimmed = note.trim()
      if (trimmed) {
        const metaParts = [
          variant.template ? `template=${variant.template}` : '',
          variant.strategy_id ? `platform=${variant.strategy_id}` : '',
          selected.length ? `tags=${selected.join(',')}` : '',
        ].filter(Boolean)
        const prefix = metaParts.length ? `[${metaParts.join(' ')}] ` : ''
        await submitFeedback({
          category: 'bug',
          text: `${prefix}${trimmed}`,
          context: {
            source: 'detail',
            stage: 'output_card',
            project_id: projectId,
          },
        }).catch(() => undefined)
      }
      setStep('done')
      onSubmitted?.()
    } finally {
      setSubmitting(false)
    }
  }

  if (step === 'rate') {
    return <Dialog open onClose={onDone} title={t('이 영상을 그대로 쓸 수 있나요?')} className="studio-feedback-dialog">
      <div className="studio-output-feedback-modal-actions" role="group" aria-label={t('이 영상을 그대로 쓸 수 있나요?')}>
        <Btn size="sm" variant="cta" onClick={() => chooseRating('ready')}>{t('바로 쓸 수 있음')}</Btn>
        <Btn size="sm" onClick={() => chooseRating('needs_edit')}>{t('조금 고치면 됨')}</Btn>
        <Btn size="sm" onClick={() => chooseRating('unusable')}>{t('쓸 수 없음')}</Btn>
      </div>
    </Dialog>
  }

  if (step === 'tags') {
    const canSubmit = selected.length > 0 || note.trim().length > 0
    return <Dialog
      open
      onClose={onDone}
      title={t('어떤 점이 아쉬웠나요? (복수 선택 가능)')}
      className="studio-feedback-dialog"
      footer={
        <div className="studio-output-feedback-foot">
          <span className="studio-output-feedback-privacy">{t('태그와 메모만 전송되며 영상이나 자막은 포함되지 않습니다.')}</span>
          <div className="studio-output-feedback-foot-btns">
            <Btn size="sm" variant="text" onClick={onDone}>{t('취소')}</Btn>
            <Btn size="sm" variant="cta" disabled={!canSubmit || submitting} onClick={() => void submitTags()}>
              {t('提交反馈')}
            </Btn>
          </div>
        </div>
      }
    >
      <div className="studio-output-feedback-pills" role="group" aria-label={t('어떤 점이 아쉬웠나요? (복수 선택 가능)')}>
        {OUTPUT_ISSUE_TAGS.map(tag => {
          const active = selected.includes(tag)
          return <button
            key={tag}
            type="button"
            className={`studio-output-feedback-pill${active ? ' is-on' : ''}`}
            aria-pressed={active}
            onClick={() => toggleTag(tag)}
          >
            {active ? `✓ ${t(ISSUE_LABELS[tag])}` : t(ISSUE_LABELS[tag])}
          </button>
        })}
      </div>
      <input
        type="text"
        className="studio-output-feedback-input"
        maxLength={240}
        value={note}
        onChange={e => setNote(e.target.value)}
        placeholder={t('구체적인 내용을 남겨주세요 (선택)')}
        aria-label={t('구체적인 내용을 남겨주세요 (선택)')}
      />
    </Dialog>
  }

  if (step === 'star') {
    return <Dialog open onClose={onDone} title={t('클립이 마음에 드셨나요? GitHub에서 Star를 눌러 오픈소스를 응원해 주세요.')} className="studio-feedback-dialog">
      <div className="studio-output-feedback-modal-actions" role="status" data-testid="output-star-prompt">
        <Btn size="sm" variant="cta" onClick={openGitHubStar}>{t('GitHub에서 Star 누르기')}</Btn>
        <Btn size="sm" variant="text" onClick={onDone}>{t('닫기')}</Btn>
      </div>
    </Dialog>
  }

  if (rating !== 'ready') {
    return <Dialog open onClose={onDone} title={t('피드백이 접수되었습니다. 템플릿과 편집 품질 개선에 반영하겠습니다.')} className="studio-feedback-dialog">
      <div className="studio-output-feedback-modal-actions" role="status">
        <Btn size="sm" variant="cta" onClick={onDone}>{t('닫기')}</Btn>
      </div>
    </Dialog>
  }

  return <Dialog open onClose={onDone} title={t('피드백 감사합니다! 도움이 되셨다면 GitHub에서 Star를 누르거나 활용 사례를 공유해 주세요.')} className="studio-feedback-dialog">
    <div className="studio-output-feedback-modal-actions" role="status" data-testid="output-ready-followup">
      <Btn size="sm" variant="cta" onClick={openGitHubStar}>{t('GitHub에서 Star 누르기')}</Btn>
      <Btn size="sm" onClick={() => { trackOutputShare(projectId, { share_target: 'use_case_discussion', ...variant }); void openExternalLink(USE_CASE_URL); onDone() }}>{t('사용 사례 공유')}</Btn>
      <Btn size="sm" variant="text" onClick={onDone}>{t('닫기')}</Btn>
    </div>
  </Dialog>
}
