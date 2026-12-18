import { t } from '../i18n'
/**
 * React 에러 바운더리 컴포넌트
 * 자식 컴포넌트의 JavaScript 오류를 잡아 오류 정보를 기록하고 대체 UI를 표시한다(스타일은 DESIGN.md를 따름: 단색, 그라데이션 없음)
 */

import { Component, ErrorInfo, ReactNode } from 'react'
import { errorHandler } from '../utils/errorHandler'
import { isDomDisplacementError, isPageTranslated } from '../utils/domTranslationGuard'
import { Btn } from '../ui'
import { captureException } from '../desktop/sentry'

interface Props {
  children: ReactNode
  fallback?: ReactNode
  onError?: (error: Error, errorInfo: ErrorInfo) => void
  showDetails?: boolean
}

interface State {
  hasError: boolean
  error: Error | null
  errorInfo: ErrorInfo | null
  errorId: string
}

const ISSUE_URL = 'https://github.com/neeunbox/autoclip-ko/issues/new/choose'

const preStyle: React.CSSProperties = {
  margin: 0,
  padding: 12,
  fontFamily: 'var(--ac-font-mono)',
  fontSize: 11.5,
  lineHeight: 1.5,
  color: 'var(--ac-sub)',
  background: 'var(--ac-line-2)',
  border: '1px solid var(--ac-line)',
  borderRadius: 10,
  overflow: 'auto',
  maxHeight: 220,
  whiteSpace: 'pre-wrap',
  wordBreak: 'break-word',
}

class ErrorBoundary extends Component<Props, State> {
  constructor(props: Props) {
    super(props)
    this.state = {
      hasError: false,
      error: null,
      errorInfo: null,
      errorId: ''
    }
  }

  static getDerivedStateFromError(error: Error): Partial<State> {
    // state를 갱신해 다음 렌더링에서 대체 UI가 표시되게 한다
    return {
      hasError: true,
      error,
      errorId: `error_${Date.now()}_${Math.random().toString(36).substr(2, 9)}`
    }
  }

  componentDidCatch(error: Error, errorInfo: ErrorInfo) {
    this.setState({ errorInfo })
    errorHandler.handleError(error, 'ReactErrorBoundary')
    captureException(error)
    if (this.props.onError) {
      this.props.onError(error, errorInfo)
    }
    console.group('React Error Boundary')
    console.error('Error:', error)
    console.error('Error Info:', errorInfo)
    console.error('Error ID:', this.state.errorId)
    console.groupEnd()
  }

  handleReload = () => {
    this.setState({ hasError: false, error: null, errorInfo: null, errorId: '' })
    window.location.reload()
  }

  handleGoHome = () => {
    this.setState({ hasError: false, error: null, errorInfo: null, errorId: '' })
    // HashRouter: 홈은 #/ 이므로 href를 그대로 바꾸면 현재 hash가 남아 제자리에서 새로고침된다
    window.location.hash = '#/'
    window.location.reload()
  }

  handleReportError = () => {
    const { error, errorInfo, errorId } = this.state
    if (!error) return
    const errorReport = {
      id: errorId,
      message: error.message,
      stack: error.stack,
      componentStack: errorInfo?.componentStack,
      timestamp: new Date().toISOString(),
      userAgent: navigator.userAgent,
      url: window.location.href,
      translated: isPageTranslated(),
    }
    console.log('Error Report:', errorReport)
    window.open(ISSUE_URL, '_blank', 'noopener')
  }

  render() {
    if (!this.state.hasError) {
      return this.props.children
    }
    if (this.props.fallback) {
      return this.props.fallback
    }

    const { error, errorInfo, errorId } = this.state
    // 브라우저의 「이 페이지 번역」이 DOM 노드를 옮겨 React 업데이트가 실패(#100)한 경우, 스스로 해결할 수 있는 안내를 보여 준다
    const translationSuspected = isDomDisplacementError(error) || isPageTranslated()

    return (
      <div
        translate="no"
        style={{
          minHeight: '100vh',
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'center',
          padding: 24,
          background: 'var(--ac-bg)',
          color: 'var(--ac-ink)',
          fontFamily: 'var(--ac-font-sans)',
        }}
      >
        <div
          style={{
            width: 'min(560px, 100%)',
            background: 'var(--ac-card)',
            border: '1px solid var(--ac-line)',
            borderRadius: 16,
            padding: '32px 32px 28px',
          }}
        >
          <div className="ac-eyebrow">{t("페이지 오류")}</div>
          <h1 style={{ margin: '10px 0 0', fontSize: 20, fontWeight: 600, lineHeight: 1.3, letterSpacing: '-0.01em' }}>
            {translationSuspected ? t("브라우저 번역으로 렌더링 중단") : t("예기치 않은 오류가 발생했습니다")}
          </h1>
          <p style={{ margin: '8px 0 0', fontSize: 13.5, color: 'var(--ac-sub)', lineHeight: 1.6, maxWidth: '60ch' }}>
            {translationSuspected ? (
              <>{t("브라우저 번역이 페이지 구조를 바꿔 오류를 일으킬 수 있습니다. 번역을 끄고 원문으로 돌아간 후 새로고침하세요. AutoClip의 언어 선택을 이용하세요.")}<span style={{ display: 'block', marginTop: 6 }}>
                  Page translation (Chrome / Edge “Translate this page”) rewrites the DOM and breaks the UI.
                  Please turn translation off, show the original page, then reload.
                </span>
              </>
            ) : (
              t("오류가 로컬에 기록되었습니다. 새로고침 후에도 계속되면 아래 정보를 포함해 GitHub Issue를 작성하세요.")
            )}
          </p>

          <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginTop: 24, flexWrap: 'wrap' }}>
            <Btn variant="cta" onClick={this.handleReload}>{t("페이지 새로고침")}</Btn>
            <Btn onClick={this.handleGoHome}>{t("홈으로")}</Btn>
            <Btn variant="text" onClick={this.handleReportError}>{t("报告问题")}</Btn>
          </div>

          {error && (
            <details style={{ marginTop: 24 }} open={!!this.props.showDetails}>
              <summary style={{ cursor: 'pointer', fontSize: 12.5, color: 'var(--ac-muted)', userSelect: 'none' }}>{t("오류 상세")}<span className="ac-mono" style={{ fontFamily: 'var(--ac-font-mono)' }}>{errorId}</span>
              </summary>
              <div style={{ display: 'grid', gap: 10, marginTop: 12 }}>
                <pre style={preStyle}>{error.message}</pre>
                {this.props.showDetails && error.stack && <pre style={preStyle}>{error.stack}</pre>}
                {this.props.showDetails && errorInfo?.componentStack && <pre style={preStyle}>{errorInfo.componentStack}</pre>}
              </div>
            </details>
          )}
        </div>
      </div>
    )
  }
}

export default ErrorBoundary
