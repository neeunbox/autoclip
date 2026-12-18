import { t } from '../../i18n'
import type { CoverView } from '../../publish/coverApi'
import { Btn, Row } from '../../ui'
import { coverPlatform } from './publishHelpers'

interface PublishCoverSectionProps {
  selected: string[]
  cover: CoverView | null
  coverImage?: string | null
  coverTitle: string
  coverSubtitle: string
  coverBadge: string
  coverBusy: boolean
  coverHint: string | null
  targetConfirmed: boolean
  busy: boolean
  onCoverTitleChange: (value: string) => void
  onCoverSubtitleChange: (value: string) => void
  onCoverBadgeChange: (value: string) => void
  onGenerateCover: () => void
  onOpenSettings: () => void
}

export default function PublishCoverSection({
  selected,
  cover,
  coverImage,
  coverTitle,
  coverSubtitle,
  coverBadge,
  coverBusy,
  coverHint,
  targetConfirmed,
  busy,
  onCoverTitleChange,
  onCoverSubtitleChange,
  onCoverBadgeChange,
  onGenerateCover,
  onOpenSettings,
}: PublishCoverSectionProps) {
  return (
    <Row stack label={t('커버')} hint={t('생성 실패나 미생성 시에도 게시 때 프레임을 쓰며 막히지 않습니다.')}>
      <div style={{ display: 'flex', flexDirection: 'column', gap: 12, width: '100%' }}>
        <div style={{
          width: '100%',
          maxWidth: 360,
          aspectRatio: coverPlatform(selected) === 'douyin' ? '9 / 16' : '16 / 9',
          background: 'var(--ac-thumb)',
          borderRadius: 12,
          overflow: 'hidden',
          border: '1px solid var(--ac-line)',
        }}>
          {cover?.url ? (
            <img src={coverImage || undefined} alt={t('커버')} style={{ width: '100%', height: '100%', objectFit: 'cover', display: 'block' }} />
          ) : (
            <div style={{ height: '100%', display: 'grid', placeItems: 'center', color: 'var(--ac-muted)', fontSize: 13 }}>
              {coverBusy ? t('커버 생성 중…') : t('아직 커버 없음')}
            </div>
          )}
        </div>
        <input className="ac-input" aria-label={t('커버 제목')} placeholder={t('커버 제목')} value={coverTitle} onChange={(e) => onCoverTitleChange(e.target.value)} />
        <input className="ac-input" aria-label={t('커버 부제')} placeholder={t('커버 부제')} value={coverSubtitle} onChange={(e) => onCoverSubtitleChange(e.target.value)} />
        <input className="ac-input" aria-label={t('커버 배지')} placeholder={t('커버 배지')} value={coverBadge} onChange={(e) => onCoverBadgeChange(e.target.value)} />
        <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
          <Btn size="sm" loading={coverBusy} disabled={!targetConfirmed || busy} onClick={onGenerateCover}>
            {cover?.url ? t('커버 다시 생성') : t('커버 생성')}
          </Btn>
          <Btn size="sm" onClick={onOpenSettings}>{t('커버 설정')}</Btn>
        </div>
        {coverHint && <p style={{ margin: 0, color: 'var(--ac-sub)', fontSize: 12.5 }}>{coverHint}</p>}
        {cover?.method === 'frame' && !coverHint && (
          <p style={{ margin: 0, color: 'var(--ac-sub)', fontSize: 12.5 }}>{t('현재는 프레임 커버입니다')}</p>
        )}
      </div>
    </Row>
  )
}
