import { t } from '../i18n'
/**
  * 단순화된 진행 상태 관리 - 고정 단계와 폴링 기반
 */

import { create } from 'zustand'
import { apiTokenHeaders } from '../services/apiToken'
import { apiConfigManager } from '../utils/apiConfig'

export interface SimpleProgress {
  project_id: string
  stage: string
  percent: number
  message: string
  ts: number
}

interface SimpleProgressState {
  // 상태 데이터
  byId: Record<string, SimpleProgress>

  // 폴링 제어
  pollingInterval: number | null
  isPolling: boolean

  // 동작 메서드
  upsert: (progress: SimpleProgress) => void
  subscribeProject: (projectId: string, intervalMs?: number) => () => void
  startPolling: (projectIds: string[], intervalMs?: number) => void
  stopPolling: () => void
  clearProgress: (projectId: string) => void
  clearAllProgress: () => void

  // 조회 메서드
  getProgress: (projectId: string) => SimpleProgress | null
  getAllProgress: () => Record<string, SimpleProgress>
}

const isDesktopShell = () =>
  typeof window !== 'undefined' && ('__TAURI_INTERNALS__' in window || '__TAURI__' in window)

export const useSimpleProgressStore = create<SimpleProgressState>((set, get) => {
  let timer: number | null = null
  let currentIntervalMs: number | null = null
  let inFlight = false
  const activeRefs = new Map<string, number>()

  const stopTimer = () => {
    if (timer !== null) {
      clearInterval(timer)
      timer = null
    }
    currentIntervalMs = null
    set({
      isPolling: false,
      pollingInterval: null,
    })
  }

  const fetchSnapshots = async () => {
    const projectIds = Array.from(activeRefs.keys())
    if (projectIds.length === 0) {
      stopTimer()
      return
    }
    if (inFlight) return
    if (isDesktopShell() && !apiConfigManager.isReady()) return

    inFlight = true
    try {
      const queryString = projectIds.map(id => `project_ids=${encodeURIComponent(id)}`).join('&')
      const response = await fetch(
        apiConfigManager.buildUrl(`/simple-progress/snapshot?${queryString}`),
        { headers: apiTokenHeaders() },
      )

      if (!response.ok) {
        throw new Error(`HTTP ${response.status}: ${response.statusText}`)
      }

      const snapshots: SimpleProgress[] = await response.json()

      snapshots.forEach(snapshot => {
        get().upsert(snapshot)
        if (isCompleted(snapshot.stage) || isFailed(snapshot.stage, snapshot.message)) {
          activeRefs.delete(snapshot.project_id)
        }
      })

      if (activeRefs.size === 0) {
        stopTimer()
      }
    } catch (error) {
      console.error('진행률 조회 실패:', error)
    } finally {
      inFlight = false
    }
  }

  const ensureTimer = (intervalMs: number) => {
    if (timer !== null && currentIntervalMs === intervalMs) return
    if (timer !== null) {
      clearInterval(timer)
      timer = null
    }
    currentIntervalMs = intervalMs
    timer = window.setInterval(() => {
      void fetchSnapshots()
    }, intervalMs)
    set({
      isPolling: true,
      pollingInterval: intervalMs,
    })
  }

  return {
    // 초기 상태
    byId: {},
    pollingInterval: null,
    isPolling: false,

    // 진행 데이터 갱신 또는 삽입
    upsert: (progress: SimpleProgress) => {
      set((state) => ({
        byId: {
          ...state.byId,
          [progress.project_id]: progress,
        },
      }))
    },

    // 프로젝트별 참조 카운트로 구독하며, 여러 카드를 한 번의 일괄 폴링으로 합침
    subscribeProject: (projectId: string, intervalMs: number = 5000) => {
      if (!projectId) return () => {}
      const prevCount = activeRefs.get(projectId) ?? 0
      activeRefs.set(projectId, prevCount + 1)
      ensureTimer(intervalMs)
      if (prevCount === 0) {
        void fetchSnapshots()
      }

      let disposed = false
      return () => {
        if (disposed) return
        disposed = true
        const count = activeRefs.get(projectId)
        if (count === undefined) return
        if (count <= 1) {
          activeRefs.delete(projectId)
        } else {
          activeRefs.set(projectId, count - 1)
        }
        if (activeRefs.size === 0) {
          stopTimer()
        }
      }
    },

    // 호환 인터페이스: 프로젝트를 공유 폴링 집합에 추가(다른 활성 프로젝트는 중단하지 않음)
    startPolling: (projectIds: string[], intervalMs: number = 5000) => {
      const validIds = projectIds.filter(Boolean)
      if (validIds.length === 0) {
        console.warn('프로젝트 ID 가 없어 조회를 건너뜀')
        return
      }
      let added = false
      for (const id of validIds) {
        if (!activeRefs.has(id)) {
          activeRefs.set(id, 1)
          added = true
        }
      }
      ensureTimer(intervalMs)
      if (added) {
        void fetchSnapshots()
      }
    },

    // 모든 폴링 중지
    stopPolling: () => {
      activeRefs.clear()
      stopTimer()
    },

    // 단일 프로젝트 진행 정보 지우기
    clearProgress: (projectId: string) => {
      set((state) => {
        const newById = { ...state.byId }
        delete newById[projectId]
        return { byId: newById }
      })
    },

    // 모든 진행 정보 지우기
    clearAllProgress: () => {
      set({ byId: {} })
    },

    // 단일 프로젝트 진행 정보 조회
    getProgress: (projectId: string) => {
      return get().byId[projectId] || null
    },

    // 모든 진행 정보 조회
    getAllProgress: () => {
      return get().byId
    },
  }
})

// 단계 표시 이름 매핑
export const STAGE_DISPLAY_NAMES: Record<string, string> = {
  get 'INGEST'() { return t("미디어 준비") },
  get 'SUBTITLE'() { return t("자막 처리") },
  get 'ANALYZE'() { return t("콘텐츠 분석") },
  get 'HIGHLIGHT'() { return t("구간 찾기") },
  get 'EXPORT'() { return t("동영상 내보내기") },
  get 'DONE'() { return t("처리 완료") },
  get 'FAILED'() { return t("처리 실패") },
}

// 단계 색상 매핑
export const STAGE_COLORS: Record<string, string> = {
  'INGEST': '#1890ff',      // 파랑
  'SUBTITLE': '#52c41a',    // 초록
  'ANALYZE': '#fa8c16',     // 주황
  'HIGHLIGHT': '#722ed1',   // 보라
  'EXPORT': '#eb2f96',      // 분홍
  'DONE': '#13c2c2',        // 청록
  'FAILED': '#ff4d4f',      // 빨강
}

// 단계 표시 이름 가져오기
export const getStageDisplayName = (stage: string): string => {
  return STAGE_DISPLAY_NAMES[stage] || stage
}

// 단계 색상 가져오기
export const getStageColor = (stage: string): string => {
  return STAGE_COLORS[stage] || '#666666'
}

// 완료 상태인지 판단
export const isCompleted = (stage: string): boolean => {
  return stage === 'DONE'
}

// 실패 상태인지 판단(구조화된 stage === 'FAILED'를 우선 매칭하고, 이전 메시지 판단도 호환)
export const isFailed = (stageOrMessage: string, message?: string): boolean => {
  const normalizedStage = String(stageOrMessage || '').trim().toUpperCase()
  if (normalizedStage === 'FAILED' || normalizedStage === 'ERROR') return true
  const text = message !== undefined ? String(message || '') : String(stageOrMessage || '')
  return text.includes('失败') || text.includes('错误') || text.includes('실패') || text.includes('오류') || /\bfailed\b/i.test(text)
}
