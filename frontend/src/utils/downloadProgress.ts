/**
  * 원본 영상 다운로드 진행률.
 *
  * 목록/상세 API는 processing_config를 settings로 직렬화하고 processing_config는 반환하지 않음.
  * `processing_config.download_progress || 0`을 쓰면 진행률이 계속 0이어서, 대기 중 프로젝트가
  * 프로젝트 카드에서 하드코딩된 5%(「가져오는 중」)로 그려져 다운로드가 5%에서 멈춘 것처럼 보임.
  * 진행률이 0이어도 download_status가 downloading이면 다운로드 중으로 보며, > 0으로 시작점을 걸러내면 안 됨.
 */

export interface DownloadFields {
  download_progress?: number | null
  download_status?: string | null
}

export interface DownloadProjectLike {
  status?: string | null
  processing_config?: DownloadFields | null
  settings?: DownloadFields | null
}

function hasDownloadFields(bag?: DownloadFields | null): bag is DownloadFields {
  return !!bag && (bag.download_progress != null || typeof bag.download_status === 'string')
}

export function downloadFields(project: DownloadProjectLike): DownloadFields | undefined {
  if (hasDownloadFields(project.processing_config)) return project.processing_config
  if (hasDownloadFields(project.settings)) return project.settings
  return undefined
}

export function readDownloadProgress(project: DownloadProjectLike): number {
  const raw = downloadFields(project)?.download_progress
  return typeof raw === 'number' && Number.isFinite(raw) ? raw : 0
}

/**
  * 다운로드 바에 그려야 할 퍼센트.
 *
  * 링크 가져오기는 먼저 다운로드 필드가 없는 pending 카드를 넣기 때문에 진행률이 5%로 그려짐.
  * 이후 목록이 0, 30 같은 실제 진행률을 가져오면 반드시 props를 따라가야 함.
  * 폴링이 아직 성공하지 못했을 때(데스크톱에서 셸 페이지에 요청이 가거나 요청 실패) 첫 번째 5에 멈춰 있으면 안 됨.
 */
export function displayedDownloadPercent(propPercent: number, polledPercent: number | null): number {
  if (typeof polledPercent === 'number' && Number.isFinite(polledPercent)) return polledPercent
  return typeof propPercent === 'number' && Number.isFinite(propPercent) ? propPercent : 0
}

export function isSourceDownloading(project: DownloadProjectLike): boolean {
  const status = project.status
  if (status !== 'pending' && status !== 'downloading') return false
  const fields = downloadFields(project)
  if (!fields) return false
  const progress = readDownloadProgress(project)
  if (progress >= 100) return false
  if (fields.download_status === 'downloading') return true
  return progress > 0
}
