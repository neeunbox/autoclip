import { workflow } from '../analytics/observer'
import { observeStudioOperation } from '../analytics/studio'
import api from '../services/api'
import type { PlatformResult } from './uploadPostApi'

export interface BilibiliPartition {
  tid: number
  name: string
}

export const DEFAULT_BILIBILI_PARTITIONS: BilibiliPartition[] = [
  { tid: 21, name: '생활 · 일상' },
  { tid: 188, name: '과학기술 · 디지털' },
  { tid: 201, name: '지식 · 과학 상식' },
  { tid: 207, name: '지식 · 경제·비즈니스' },
  { tid: 17, name: '게임 · 싱글 플레이 게임' },
  { tid: 171, name: '게임 · e스포츠' },
  { tid: 181, name: '영화·드라마 · 이야기' },
  { tid: 5, name: '예능' },
  { tid: 3, name: '음악' },
  { tid: 160, name: '생활 · 종합' },
]

export interface BilibiliConfigView {
  configured: boolean
  source: string
  nickname: string
  uid: string
  note?: string | null
  partitions?: BilibiliPartition[]
  lines?: string[]
}

export interface BilibiliQrStartView {
  ok: boolean
  session_id: string
  qr_image: string
  expires_in: number
}

export interface BilibiliQrPollView {
  ok: boolean
  status: 'pending' | 'scanned' | 'confirmed' | 'expired'
  message?: string
  configured?: boolean
  source?: string
  nickname?: string
  uid?: string
  note?: string | null
}

export interface BilibiliJobView {
  job_id: string
  status: 'queued' | 'running' | 'completed' | 'scheduled' | 'failed' | string
  error?: string
  request_id?: string
  results?: PlatformResult[]
}

export interface BilibiliPublishBody {
  output_variant_id?: string
  title?: string
  description?: string
  subtitles: boolean
  title_card: boolean
  scheduled_date?: string
  timezone?: string
  visibility: 'private' | 'public'
  tid?: number
}

export const bilibiliApi = {
  getConfig: (): Promise<BilibiliConfigView> => api.get('/publish/bilibili/config'),
  saveConfig: (body: { cookie: string }): Promise<BilibiliConfigView & { ok?: boolean }> =>
    api.put('/publish/bilibili/config', body),
  clearConfig: (): Promise<BilibiliConfigView & { ok?: boolean }> => api.delete('/publish/bilibili/config'),
  startQrLogin: (): Promise<BilibiliQrStartView> => api.post('/publish/bilibili/qr-login'),
  pollQrLogin: (sessionId: string): Promise<BilibiliQrPollView> =>
    api.get(`/publish/bilibili/qr-login/${encodeURIComponent(sessionId)}`),
  start: (projectId: string, clipId: string, body: BilibiliPublishBody): Promise<{ ok: boolean; job_id: string; status: string }> =>
    observeStudioOperation('social_publish', () => api.post(`/publish/bilibili/${projectId}/clips/${clipId}`, body), undefined, { ...workflow.context(projectId), source_type: /^studio-[a-f0-9]{32}$/.test(clipId) ? 'studio' : 'legacy', gateway: 'bilibili', scheduled: !!body.scheduled_date }),
  job: (jobId: string): Promise<BilibiliJobView> => api.get(`/publish/bilibili/jobs/${jobId}`),
}
