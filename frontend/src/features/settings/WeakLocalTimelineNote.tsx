import { t } from '../../i18n'

/** Non-blocking. The save bar stays available. */
export default function WeakLocalTimelineNote() {
  return (
    <p className="ac-note" role="status">
      {t('이 로컬 모델은 클립을 만들지 못하는 경우가 많습니다. 더 큰 모델이나 클라우드 모델을 쓰세요.')}
    </p>
  )
}
