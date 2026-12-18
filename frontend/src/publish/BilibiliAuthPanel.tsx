import React, { useCallback, useEffect, useRef, useState } from 'react'
import { acToast } from '../ui/toast'
import { t } from '../i18n'
import { Btn, StatusDot } from '../ui'
import { bilibiliApi } from './bilibiliApi'
import { notifyConnectorsChanged, type ConnectorsOverview } from './connectorsApi'
import { readApiDetail } from './uploadPost'

export const BilibiliAuthPanel: React.FC<{
  active: boolean
  channel?: ConnectorsOverview['channels']['bilibili']
  error: string | null
  setError: (msg: string | null) => void
  refreshOverview: () => Promise<ConnectorsOverview | null>
  onAuthorized?: (platform: string, overview?: ConnectorsOverview) => void
  onClose: () => void
}> = ({ active, channel, error, setError, refreshOverview, onAuthorized, onClose }) => {
  const [qrLoading, setQrLoading] = useState(false)
  const [qrSessionId, setQrSessionId] = useState<string | null>(null)
  const [qrImage, setQrImage] = useState<string | null>(null)
  const [qrStatus, setQrStatus] = useState<'idle' | 'pending' | 'scanned' | 'expired'>('idle')
  const [biliCookie, setBiliCookie] = useState('')
  const [savingBili, setSavingBili] = useState(false)
  const [clearingBili, setClearingBili] = useState(false)
  const qrPollRef = useRef(0)
  const qrStartRef = useRef(0)

  const stopQr = useCallback(() => {
    qrStartRef.current += 1
    qrPollRef.current += 1
    setQrLoading(false)
    setQrSessionId(null)
    setQrImage(null)
    setQrStatus('idle')
  }, [])

  const startQr = useCallback(async () => {
    const startGen = ++qrStartRef.current
    qrPollRef.current += 1
    setQrSessionId(null)
    setQrImage(null)
    setQrStatus('idle')
    setQrLoading(true)
    setError(null)
    try {
      const started = await bilibiliApi.startQrLogin()
      if (qrStartRef.current !== startGen) return
      setQrImage(started.qr_image)
      setQrSessionId(started.session_id)
      setQrStatus('pending')
    } catch (err) {
      if (qrStartRef.current !== startGen) return
      setError(readApiDetail(err, t('게시에 실패했습니다')))
    } finally {
      if (qrStartRef.current === startGen) setQrLoading(false)
    }
  }, [setError])

  useEffect(() => {
    if (!active) {
      stopQr()
      return
    }
    void startQr()
    return () => {
      qrStartRef.current += 1
      qrPollRef.current += 1
    }
  }, [active, startQr, stopQr])

  const qrPolling = active && Boolean(qrSessionId) && qrStatus !== 'expired'

  useEffect(() => {
    if (!qrPolling || !qrSessionId) return
    const run = ++qrPollRef.current
    let timer: ReturnType<typeof setTimeout> | undefined
    const tick = async () => {
      try {
        const res = await bilibiliApi.pollQrLogin(qrSessionId)
        if (qrPollRef.current !== run) return
        if (res.status === 'confirmed') {
          setQrSessionId(null)
          setQrImage(null)
          setQrStatus('idle')
          acToast.success(t('publish.bili.qr_success', { name: res.nickname || t('Bilibili') }))
          notifyConnectorsChanged()
          const next = await refreshOverview()
          onAuthorized?.('bilibili', next ?? undefined)
          onClose()
          return
        }
        if (res.status === 'expired') {
          setQrStatus('expired')
          return
        }
        setQrStatus(res.status === 'scanned' ? 'scanned' : 'pending')
        timer = setTimeout(() => { void tick() }, 2000)
      } catch (err) {
        if (qrPollRef.current !== run) return
        setError(readApiDetail(err, t('게시에 실패했습니다')))
        setQrStatus('expired')
      }
    }
    timer = setTimeout(() => { void tick() }, 1500)
    return () => {
      if (timer) clearTimeout(timer)
      qrPollRef.current += 1
    }
  }, [qrPolling, qrSessionId, onAuthorized, onClose, refreshOverview, setError])

  const saveBiliCookie = async () => {
    const val = biliCookie.trim()
    if (!val) {
      setError(t('Bilibili에 로그인한 뒤 개발자 도구 Application → Cookies에서 SESSDATA, bili_jct, DedeUserID를 복사하세요. 이 기기에만 저장됩니다.'))
      return
    }
    setSavingBili(true)
    setError(null)
    try {
      const saved = await bilibiliApi.saveConfig({ cookie: val })
      setBiliCookie('')
      stopQr()
      acToast.success(saved.nickname ? `${t('쿠키를 확인하고 저장했습니다')} · ${saved.nickname}` : t('쿠키를 확인하고 저장했습니다'))
      notifyConnectorsChanged()
      const next = await refreshOverview()
      onAuthorized?.('bilibili', next ?? undefined)
      onClose()
    } catch (err) {
      setError(readApiDetail(err, t('게시에 실패했습니다')))
    } finally {
      setSavingBili(false)
    }
  }

  const clearBili = async () => {
    setClearingBili(true)
    setError(null)
    try {
      stopQr()
      await bilibiliApi.clearConfig()
      acToast.success(t('이 기기에 저장된 Bilibili 계정을 지웠습니다'))
      notifyConnectorsChanged()
      await refreshOverview()
    } catch (err) {
      setError(readApiDetail(err, t('게시에 실패했습니다')))
    } finally {
      setClearingBili(false)
    }
  }

  return (
    <div className="ac-auth-panel">
      {channel?.configured && (
        <div className="ac-auth-actions ac-auth-actions--spread">
          <StatusDot tone="ok" label={t('연결됨 · {{name}}', { name: channel.nickname || t('Bilibili') })} />
          {channel.source === 'file' && (
            <Btn size="sm" variant="danger" loading={clearingBili} onClick={() => void clearBili()}>
              {t('저장된 계정 지우기')}
            </Btn>
          )}
        </div>
      )}
      <div className="ac-auth-qr-box">
        {qrImage ? (
          <img
            src={qrImage}
            alt={t('publish.bili.qr_label')}
            className="ac-auth-qr-img"
            style={{ opacity: qrStatus === 'expired' ? 0.35 : 1 }}
          />
        ) : (
          <div className="ac-auth-qr-img" style={{ display: 'grid', placeItems: 'center', color: 'var(--ac-muted)', fontSize: 12 }}>
            {qrLoading ? t('처리 중입니다') : t('publish.bili.qr_label')}
          </div>
        )}
        <div className="ac-auth-qr-meta">
          <StatusDot
            tone={qrStatus === 'expired' ? 'error' : qrStatus === 'scanned' ? 'ok' : 'accent'}
            label={
              qrLoading
                ? t('처리 중입니다')
                : qrStatus === 'scanned'
                  ? t('publish.bili.qr_scanned')
                  : qrStatus === 'expired'
                    ? t('publish.bili.qr_expired')
                    : t('publish.bili.qr_waiting')
            }
          />
          <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
            <Btn size="sm" loading={qrLoading} onClick={() => void startQr()}>
              {qrImage ? t('publish.bili.qr_refresh') : t('publish.bili.qr_start')}
            </Btn>
          </div>
          {error && <p className="ac-auth-card-error" role="alert">{error}</p>}
        </div>
      </div>
      <details className="ac-disclosure" style={{ marginTop: 2 }}>
        <summary>{t('publish.bili.cookie_fallback')}</summary>
        <div className="ac-auth-panel" style={{ marginTop: 10 }}>
          <div className="ac-auth-field">
            <label htmlFor="ac-bili-cookie-input">{t('Bilibili 쿠키')}</label>
            <small>{t('Bilibili에 로그인한 뒤 개발자 도구 Application → Cookies에서 SESSDATA, bili_jct, DedeUserID를 복사하세요. 이 기기에만 저장됩니다.')}</small>
            <textarea
              id="ac-bili-cookie-input"
              className="ac-input ac-textarea"
              style={{ minHeight: 72 }}
              autoComplete="off"
              spellCheck={false}
              aria-label={t('Bilibili 쿠키')}
              value={biliCookie}
              onChange={(e) => setBiliCookie(e.target.value)}
            />
          </div>
          <div className="ac-auth-actions">
            <Btn size="sm" variant="cta" loading={savingBili} onClick={() => void saveBiliCookie()}>
              {t('저장하고 확인')}
            </Btn>
          </div>
        </div>
      </details>
    </div>
  )
}
