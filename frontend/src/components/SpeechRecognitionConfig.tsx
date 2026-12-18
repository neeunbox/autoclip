import { t } from '../i18n'
import { useTranslation } from 'react-i18next'
import { pipInstallErrorText } from '../utils/pipInstallError'
import { whisperModelErrorText } from '../utils/whisperModelError'
import React, { useCallback, useEffect, useRef, useState } from 'react'
import { Popconfirm, Select } from 'antd'
import { acToast } from '../ui/toast'
import { speechApi, WhisperRuntimeStatus, WhisperModel, WhisperModelSource } from '../services/api'
import { Btn, Row } from '../ui'
import LocalModelPrepare from '../features/settings/LocalModelPrepare'

interface SpeechRecognitionConfigProps {
  hideProvider?: boolean
  selectedModel?: string
  onModelChange?: (model: string) => void
  active?: boolean
}

// Whisper 런타임 + 모델 관리 — Calm Premium 행 방식 레이아웃(DESIGN.md 참고)
const SpeechRecognitionConfig: React.FC<SpeechRecognitionConfigProps> = ({ selectedModel = 'base', onModelChange, hideProvider = false, active = true }) => {
  useTranslation()
  const [runtime, setRuntime] = useState<WhisperRuntimeStatus | null>(null)
  const [models, setModels] = useState<WhisperModel[]>([])
  const [loading, setLoading] = useState(true)
  const pendingModel = useRef<string | null>(null)
  const cancelRequested = useRef(false)
  const [preparing, setPreparing] = useState(false)
  const [cancelling, setCancelling] = useState(false)
  const timer = useRef<number | null>(null)
  const [modelSource, setModelSource] = useState<WhisperModelSource>('auto')
  useEffect(() => { speechApi.getModelSource().then(v => setModelSource(v.source)).catch(() => undefined) }, [])
  const changeModelSource = async (source: WhisperModelSource) => {
    const previous = modelSource
    setModelSource(source)
    try { await speechApi.setModelSource(source) } catch { setModelSource(previous); acToast.error(t('저장하지 못했습니다. 다시 시도하세요.')) }
  }

  const refresh = useCallback(async () => {
    try {
      const [rt, ms] = await Promise.all([speechApi.getRuntimeStatus(), speechApi.getModels()])
      setRuntime(rt)
      setModels(Array.isArray(ms) ? ms : [])
    } catch {
      // Keep the existing status until the next refresh.
    } finally {
      setLoading(false)
    }
  }, [])

  // 설치 중이거나 모델을 다운로드 중일 때는 폴링을 빠르게 한다
  const needsFastPoll = (rt: WhisperRuntimeStatus | null, ms: WhisperModel[]) =>
    rt?.status === 'installing' || ms.some((m) => m.status === 'downloading')

  useEffect(() => {
    if (!active) return
    refresh()
    return () => {
      if (timer.current) {
        window.clearInterval(timer.current)
        timer.current = null
      }
    }
  }, [active, refresh])

  useEffect(() => {
    if (timer.current) {
      window.clearInterval(timer.current)
      timer.current = null
    }
    if (!active) return
    timer.current = window.setInterval(refresh, needsFastPoll(runtime, models) ? 2000 : 15000)
    return () => {
      if (timer.current) {
        window.clearInterval(timer.current)
        timer.current = null
      }
    }
  }, [active, runtime, models, refresh])

  const handleInstall = async () => {
    try {
      await speechApi.installRuntime()
      if (cancelRequested.current) {
        await speechApi.cancelInstall().catch(() => undefined)
        setPreparing(false)
        await refresh()
        return
      }
      acToast.info(t("설치 시작됨"))
      setRuntime((p) => (p ? { ...p, status: 'installing', progress: 5 } : p))
      refresh()
    } catch (e: any) {
      pendingModel.current = null
      setPreparing(false)
      acToast.error(e?.response?.data?.detail || t("설치 실패"))
    }
  }

  const handleUninstall = async () => {
    try {
      await speechApi.uninstallRuntime()
      acToast.success(t("제거 완료"))
      refresh()
    } catch {
      acToast.error(t("제거 실패"))
    }
  }

  const handleDownload = async (model: string) => {
    try {
      const result = await speechApi.downloadModel(model)
      if (cancelRequested.current) {
        await speechApi.cancelDownload(model).catch(() => undefined)
        setPreparing(false)
        await refresh()
        return
      }
      if (result?.status !== 'installed') {
        acToast.info(t("{{value1}} 다운로드 시작", { value1: model }))
        setModels((prev) => prev.map((m) => (m.name === model ? { ...m, status: 'downloading' } : m)))
      }
      refresh()
    } catch (e: any) {
      acToast.error(e?.response?.data?.detail || t("다운로드 실패"))
    }
  }

  const handleDelete = async (model: string) => {
    try {
      await speechApi.deleteModel(model)
      acToast.success(t("{{value1}} 삭제 완료", { value1: model }))
      refresh()
    } catch {
      acToast.error(t("삭제 실패"))
    }
  }

  useEffect(() => {
    if (runtime?.status === 'error') { pendingModel.current = null; setPreparing(false) }
    if (runtime?.status === 'installed' && pendingModel.current) {
      const model = pendingModel.current
      pendingModel.current = null
      void handleDownload(model).finally(() => setPreparing(false))
    }
  }, [runtime?.status])

  const selected = models.find(m => m.name === selectedModel)
  const installed = runtime?.status === 'installed'
  const installing = runtime?.status === 'installing'
  const downloading = selected?.status === 'downloading'
  const ready = installed && selected?.status === 'downloaded'
  const prepare = async () => {
    cancelRequested.current = false
    setPreparing(true)
    if (installed) {
      await handleDownload(selectedModel)
      setPreparing(false)
    } else {
      pendingModel.current = selectedModel
      await handleInstall()
    }
  }
  const handleCancel = async () => {
    if (cancelling) return
    cancelRequested.current = true
    setCancelling(true)
    pendingModel.current = null
    try {
      if (installing) {
        await speechApi.cancelInstall()
      } else if (downloading) {
        await speechApi.cancelDownload(selectedModel)
      }
      setPreparing(false)
      await refresh()
    } catch {
      setPreparing(false)
      await refresh()
    } finally {
      setCancelling(false)
    }
  }

  return <div className="ac-rows">
    {!hideProvider && <Row label={t('提供商')} hint={t('이 컴퓨터에서 오디오를 자막으로 변환합니다. 오디오를 업로드하지 않으며 API 키가 필요 없습니다.')}>
      <span>{t('Whisper · 로컬')}</span>
    </Row>}
    <Row wide label={t('받아쓰기 모델')} hint={t('영상에 자막이 없을 때 사용합니다. 모델이 클수록 대체로 정확하지만 시간과 메모리가 더 필요합니다.')}>
      <Select aria-label={t('받아쓰기 모델')} style={{ width: '100%' }} value={selectedModel} loading={loading} disabled={preparing || installing || downloading}
        options={(models.length
          ? models.map(m => ({ value: m.name, label: `${m.name} · ${m.size}${m.recommended ? ` · ${t('이 기기에 추천')}` : ''}` }))
          : ['tiny', 'base', 'small', 'medium', 'large-v3-turbo', 'large-v3'].map(name => ({ value: name, label: name })))}
        onChange={onModelChange} />
    </Row>
    <LocalModelPrepare
      ready={ready}
      preparing={installing || downloading || preparing}
      progress={installing ? runtime?.progress ?? 5 : selected?.downloadProgress ?? 0}
      hint={runtime?.status === 'error' ? pipInstallErrorText(t, runtime) : selected?.status === 'error' && installed ? whisperModelErrorText(t, selected) : t('자막이 없는 영상은 처음에 로컬 받아쓰기 구성요소를 다운로드해야 합니다(약 220 MB, 네트워크가 느리면 약 15분). 기다리기 싫으면 클라우드 받아쓰기로 바꿀 수 있습니다.')}
      busyHint={installing ? t('구성 요소를 준비하는 중…') : t('모델을 다운로드하는 중…')}
      disabled={runtime?.platform_supported === false || loading || !runtime}
      onPrepare={() => void prepare()}
      onCancel={() => void handleCancel()}
      cancelling={cancelling} />
    {!runtime && !loading && <p className="ac-note">{t('로컬 모델 상태를 일시적으로 읽을 수 없습니다.')} <Btn variant="text" size="sm" onClick={() => void refresh()}>{t('재시도')}</Btn></p>}
    <details className="ac-disclosure"><summary>{t('로컬 모델 관리')}</summary>
      <Row label={t('모델 다운로드 소스')} hint={t('자동: 공식 소스에 연결할 수 없으면 hf-mirror 미러를 사용합니다.')}>
        <Select aria-label={t('모델 다운로드 소스')} style={{ minWidth: 180 }} value={modelSource} disabled={downloading}
          options={[{ value: 'auto', label: t('자동') }, { value: 'huggingface', label: 'Hugging Face' }, { value: 'hf-mirror', label: t('hf-mirror (미러)') }]}
          onChange={value => void changeModelSource(value as WhisperModelSource)} />
      </Row>
      {models.filter(m => m.status === 'downloaded').map(m => <Row key={m.name} label={`${m.name} · ${m.size}`}>
        <Popconfirm title={t('{{value1}} 모델을 삭제할까요?', { value1: m.name })} onConfirm={() => handleDelete(m.name)} okText={t('삭제')} cancelText={t('취소')}><Btn variant="danger" size="sm">{t('삭제')}</Btn></Popconfirm>
      </Row>)}
      {installed && <Row label={t('로컬 받아쓰기 구성 요소')}><Popconfirm title={t('Whisper 런타임을 제거할까요? 다운로드한 모델은 유지됩니다.')} onConfirm={handleUninstall} okText={t('卸载')} cancelText={t('취소')}><Btn variant="danger" size="sm">{t('卸载')}</Btn></Popconfirm></Row>}
      {runtime?.log_tail && <pre className="ac-note" style={{ maxHeight: 120, overflow: 'auto', whiteSpace: 'pre-wrap' }}>{runtime.log_tail}</pre>}
    </details>
  </div>
}

export default SpeechRecognitionConfig
