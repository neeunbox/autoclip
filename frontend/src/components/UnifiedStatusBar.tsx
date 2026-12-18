import { t } from '../i18n'
import { useTranslation } from 'react-i18next'
/**
 * 통합 상태 표시줄 컴포넌트 - 기존의 복잡한 진행 시스템을 대체
 * 다운로드 중, 처리 중, 완료 등의 상태를 통일해서 표시
 */

import React, { useEffect, useRef, useState } from 'react'
import { Progress, Typography } from 'antd'
import { useSimpleProgressStore, getStageDisplayName, getStageColor, isCompleted, isFailed } from '../stores/useSimpleProgressStore'
import { apiTokenHeaders } from '../services/apiToken'
import { apiConfigManager } from '../utils/apiConfig'
import { displayedDownloadPercent, readDownloadProgress } from '../utils/downloadProgress'
import { getKeepAwakeController } from '../features/studio/keepAwake'

const { Text } = Typography

interface UnifiedStatusBarProps {
  projectId: string
  status: string
  downloadProgress?: number
  onStatusChange?: (status: string) => void
  onDownloadProgressUpdate?: (progress: number) => void
}

export const UnifiedStatusBar: React.FC<UnifiedStatusBarProps> = ({
  projectId,
  status,
  downloadProgress = 0,
  onStatusChange,
  onDownloadProgressUpdate
}) => {
  useTranslation()
  const progress = useSimpleProgressStore(state => state.byId[projectId] ?? null)
  const notifiedTerminalRef = useRef<string | null>(null)
  // null: 이번에는 아직 API에서 진행률을 읽지 못했다는 뜻. useState(downloadProgress)를 쓰면 안 된다.
  // 그러면 카드가 처음 마운트될 때의 5% 자리표시값이 계속 남아 있게 된다.
  const [polledProgress, setPolledProgress] = useState<number | null>(null)
  const shownDownloadProgress = displayedDownloadPercent(downloadProgress, polledProgress)

  useEffect(() => {
    setPolledProgress(null)
    notifiedTerminalRef.current = null
  }, [projectId])

  const isTerminal = Boolean(progress && (isCompleted(progress.stage) || isFailed(progress.stage, progress.message)))
  const shouldPoll = (status === 'processing' || status === 'pending') && !isTerminal

  // 프로젝트별 참조 카운트로 진행률 폴링을 구독하며, progress 객체에 의존하지 않아 갱신할 때마다 타이머를 다시 만들지 않는다
  useEffect(() => {
    if (!shouldPoll) return
    return useSimpleProgressStore.getState().subscribeProject(projectId, 5000)
  }, [projectId, shouldPoll])


  // Report this card's running state to keep-awake (project store also covers Home).
  useEffect(() => {
    const producing = status === 'processing' || status === 'pending'
    getKeepAwakeController().setSource(`statusbar:${projectId}`, producing)
    return () => getKeepAwakeController().setSource(`statusbar:${projectId}`, false)
  }, [status, projectId])

  // 다운로드 진행률 폴링
  useEffect(() => {
    if (status === 'downloading') {
      let cancelled = false
      const pollDownloadProgress = async () => {
        try {
          console.log(`다운로드 진행률 조회: ${projectId}`)
          const response = await fetch(
            apiConfigManager.buildUrl(`/projects/${projectId}`),
            { headers: apiTokenHeaders() },
          )
          if (cancelled || !response.ok) {
            if (!cancelled && !response.ok) {
              console.error('프로젝트 데이터 가져오기 실패:', response.status, response.statusText)
            }
            return
          }
          const projectData = await response.json()
          if (cancelled) return
          console.log('프로젝트 데이터:', projectData)
          const newProgress = readDownloadProgress(projectData)
          console.log(`다운로드 진행률 갱신: ${newProgress}%`)
          setPolledProgress(newProgress)
          onDownloadProgressUpdate?.(newProgress)

          if (newProgress >= 100) {
            console.log('다운로드 완료, 처리 상태로 전환')
            setTimeout(() => {
              onStatusChange?.('processing')
            }, 1000)
          }
        } catch (error) {
          if (!cancelled) console.error('다운로드 진행률 가져오기 실패:', error)
        }
      }

      // 즉시 한 번 가져오기
      pollDownloadProgress()
      
      // 5초마다 폴링해 잦은 요청을 줄인다
      const interval = setInterval(pollDownloadProgress, 5000)
      
      return () => {
        cancelled = true
        clearInterval(interval)
      }
    }
  }, [status, projectId, onDownloadProgressUpdate, onStatusChange])

  // 처리 상태 변화
  useEffect(() => {
    if (!progress) return
    if (isCompleted(progress.stage) || isFailed(progress.stage, progress.message)) {
      const nextStatus = isCompleted(progress.stage) ? 'completed' : 'failed'
      const terminalKey = `${projectId}:${nextStatus}:${progress.ts}`
      if (notifiedTerminalRef.current !== terminalKey) {
        notifiedTerminalRef.current = terminalKey
        onStatusChange?.(nextStatus)
      }
    }
  }, [projectId, progress, onStatusChange])

  // ===== Calm Premium 상태 표시(DESIGN.md 참고) =====
  // 진행 중: 가는 진행선 + 라벨 + 오른쪽 mono 퍼센트
  const ProgressRow = ({ label, percent }: { label: string; percent: number }) => (
    <div style={{ width: '100%' }}>
      <div style={{ height: 4, background: 'var(--ac-line)', borderRadius: 999, overflow: 'hidden' }}>
        <div style={{ height: '100%', width: `${Math.max(0, Math.min(100, percent))}%`, background: 'var(--ac-accent)', borderRadius: 999, transition: 'width .4s ease' }} />
      </div>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginTop: 9 }}>
        <span style={{ color: 'var(--ac-sub)', fontSize: 12.5 }}>{label}</span>
        <span className="ac-mono" style={{ color: 'var(--ac-accent)', fontSize: 12.5 }}>{Math.round(percent)}%</span>
      </div>
    </div>
  )
  // 종료 상태: 작은 원 + 라벨
  const StatusRow = ({ label, dot, color }: { label: string; dot: string; color: string }) => (
    <div style={{ display: 'flex', alignItems: 'center', gap: 7, height: 4 + 9 + 12.5 + 2, minHeight: 26 }}>
      <span style={{ width: 6, height: 6, borderRadius: '50%', background: dot, flex: '0 0 auto' }} />
      <span style={{ color, fontSize: 12.5 }}>{label}</span>
    </div>
  )

  if (status === 'importing') return <ProgressRow label={t("导入中")} percent={downloadProgress} />
  if (status === 'downloading') return <ProgressRow label={t("다운로드 중")} percent={shownDownloadProgress} />

  if (status === 'processing') {
    if (!progress) return <ProgressRow label={t("초기화 중")} percent={0} />
    const { stage, percent, message } = progress
    if (isFailed(stage, message)) return <StatusRow label={t("처리 실패")} dot="var(--ac-error)" color="var(--ac-error)" />
    return <ProgressRow label={getStageDisplayName(stage)} percent={percent} />
  }

  if (status === 'completed') return <StatusRow label={t("已完成")} dot="var(--ac-ok)" color="var(--ac-sub)" />
  if (status === 'failed') return <StatusRow label={t("처리 실패")} dot="var(--ac-error)" color="var(--ac-error)" />

  // 대기
  return <StatusRow label={t("等待中")} dot="var(--ac-muted)" color="var(--ac-muted)" />
}

// 간소화된 진행 막대 컴포넌트 - 상세 진행 표시용
interface SimpleProgressDisplayProps {
  projectId: string
  status: string
  showDetails?: boolean
}

export const SimpleProgressDisplay: React.FC<SimpleProgressDisplayProps> = ({
  projectId,
  status,
  showDetails = false
}) => {
  useTranslation()
  const { getProgress } = useSimpleProgressStore()
  const progress = getProgress(projectId)

  if (status !== 'processing' || !progress || !showDetails) {
    return null
  }

  const { stage, percent, message } = progress
  const stageColor = getStageColor(stage)

  return (
    <div style={{ marginTop: '8px' }}>
      <Progress
        percent={percent}
        strokeColor={stageColor}
        showInfo={true}
        size="small"
        format={(percent) => `${percent}%`}
      />
      {message && (
        <Text type="secondary" style={{ fontSize: '11px', display: 'block', marginTop: '4px' }}>
          {message}
        </Text>
      )}
    </div>
  )
}
