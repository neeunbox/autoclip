import { useEffect, useRef, useState } from 'react'
import { projectApi } from '../services/api'
import { Project, useProjectStore } from '../store/useProjectStore'

/** Wire a backend-ready signal to an immediate project-list refresh (#487/#502). */
export function bindRestartRefresh(
  subscribeRestart: (onRestart: () => void) => () => void,
  refresh: () => void | Promise<void>,
): () => void {
  return subscribeRestart(() => {
    void Promise.resolve(refresh()).catch(() => undefined)
  })
}

interface UseProjectPollingOptions {
  interval?: number // 폴링 간격, 기본 10초
  onProjectsUpdate?: (projects: Project[]) => void
  enabled?: boolean // 폴링 사용 여부
  /** Same shape as studio observeWorkspace: fire when the shell has a ready backend again. */
  subscribeRestart?: (onRestart: () => void) => () => void
}

export const useProjectPolling = ({
  interval = 30000, // 기본 30초, 잦은 요청 줄임
  onProjectsUpdate,
  enabled = true,
  subscribeRestart,
}: UseProjectPollingOptions = {}) => {
  const [isPolling, setIsPolling] = useState(false)
  const intervalRef = useRef<number | null>(null)
  const [lastUpdateTime, setLastUpdateTime] = useState<number>(Date.now())

    const startPolling = () => {
    if (!enabled || intervalRef.current) return

    setIsPolling(true)
    
    const poll = async () => {
      try {
        // isDragging 상태를 실시간으로 가져옴
        const currentIsDragging = useProjectStore.getState().isDragging
        
        // 드래그 중이면 이번 폴링은 건너뜀
        if (currentIsDragging) {
          console.log('Skipping poll: dragging in progress')
          return
        }
        
        console.log('Polling projects...')
        const projects = await projectApi.getProjects()
        console.log('Polled projects:', projects)
        
        // projects가 배열 타입인지 확인
        const safeProjects = Array.isArray(projects) ? projects : []
        const hasProcessingProjects = safeProjects.some(p => p.status === 'processing')
        
        if (onProjectsUpdate) {
          console.log('Calling onProjectsUpdate with:', safeProjects)
          onProjectsUpdate(safeProjects)
        }
        
        setLastUpdateTime(Date.now())
        
        // 스마트 폴링: 처리 중인 프로젝트가 없으면 폴링 간격을 늘림
        if (!hasProcessingProjects) {
          // 활성 프로젝트가 없으면 폴링 빈도를 더 줄일 수 있음
          console.log('활성 프로젝트가 없어 조회 빈도를 줄임')
        }
      } catch (error) {
        console.error('Polling error:', error)
      }
    }

    // 즉시 한 번 실행
    poll()
    
    // 타이머 설정
    intervalRef.current = window.setInterval(poll, interval)
  }

  const stopPolling = () => {
    if (intervalRef.current) {
      clearInterval(intervalRef.current)
      intervalRef.current = null
    }
    setIsPolling(false)
  }

  const refreshNow = async () => {
    try {
      const projects = await projectApi.getProjects()
      // projects가 배열 타입인지 확인
      const safeProjects = Array.isArray(projects) ? projects : []
      if (onProjectsUpdate) {
        onProjectsUpdate(safeProjects)
      }
      setLastUpdateTime(Date.now())
      return safeProjects
    } catch (error) {
      console.error('Manual refresh error:', error)
      throw error
    }
  }

  useEffect(() => {
    if (enabled) {
      startPolling()
    } else {
      stopPolling()
    }

    return () => {
      stopPolling()
    }
  }, [enabled, interval])

  // #487/#502: after autoclip-backend respawns, do not wait for the 30s poll —
  // refresh so home cards pick up service_restarted / catalog copy immediately.
  useEffect(() => {
    if (!enabled || !subscribeRestart) return
    // refreshNow returns Promise<Project[]>; bindRestartRefresh only needs void/Promise<void>.
    return bindRestartRefresh(subscribeRestart, () => { void refreshNow() })
  }, [enabled, subscribeRestart])

  return {
    isPolling,
    lastUpdateTime,
    startPolling,
    stopPolling,
    refreshNow
  }
}

export default useProjectPolling