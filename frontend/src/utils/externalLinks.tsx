import { t } from '../i18n'
import { useTranslation } from 'react-i18next'
import React from 'react'

/**
  * 외부 링크 처리 유틸
  * Tauri 환경에서 외부 링크를 안전하게 엶
 */

// Tauri 환경인지 감지
const isTauri = () => {
  return typeof window !== 'undefined' && Boolean((window as any).__TAURI__ || (window as any).__TAURI_INTERNALS__)
}

/**
  * 외부 링크 열기
  * @param url 열 URL
 */
export const openExternalLink = async (url: string) => {
  try {
    if (isTauri()) {
      // Tauri 환경에서는 shell API 사용
      const { open } = await import('@tauri-apps/plugin-shell')
      await open(url)
    } else {
      // Web 환경에서는 일반 방식 사용
      window.open(url, '_blank', 'noopener,noreferrer')
    }
  } catch (error) {
    console.error('외부 링크 열기 실패:', error)
    // 대체 처리: window.open 시도
    try {
      window.open(url, '_blank', 'noopener,noreferrer')
    } catch (fallbackError) {
      console.error('대체 방식으로 링크 열기도 실패:', fallbackError)
      // 마지막 대체: 링크를 클립보드에 복사
      try {
        await navigator.clipboard.writeText(url)
        alert(t("링크 복사 완료: {{value1}}", { value1: url }))
      } catch (clipboardError) {
        console.error('클립보드 복사 실패:', clipboardError)
        alert(t("직접 방문하세요: {{value1}}", { value1: url }))
      }
    }
  }
}

/**
  * 클릭 가능한 외부 링크 컴포넌트 생성
  * @param url 링크 주소
  * @param text 표시 텍스트
  * @param className CSS 클래스명
 */
export const ExternalLink: React.FC<{
  url: string
  text: string
  className?: string
}> = ({ url, text, className }) => {
  useTranslation()
  const handleClick = (e: React.MouseEvent) => {
    e.preventDefault()
    openExternalLink(url)
  }

  return (
    <a
      href={url}
      onClick={handleClick}
      className={className}
      style={{ 
        color: '#1890ff',
        cursor: 'pointer',
        textDecoration: 'underline'
      }}
    >
      {text}
    </a>
  )
}
