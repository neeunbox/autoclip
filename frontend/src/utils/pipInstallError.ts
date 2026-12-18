type Translate = (key: string, values?: Record<string, unknown>) => string

/** 구성 요소 설치(Whisper / 인물 인식) 실패 원인: 백엔드가 안정적인 error_code를 주고 화면이 언어별로 표시. code가 없으면 백엔드 원문 사용. */
export function pipInstallErrorText(t: Translate, status?: { error_code?: string; message?: string } | null): string {
  switch (status?.error_code) {
    case 'pip_network':
      return t('설치 실패: pip 인덱스에 연결할 수 없습니다. 네트워크나 프록시를 확인한 뒤 다시 시도하거나, 환경 변수 PIP_INDEX_URL에 사용 가능한 인덱스를 지정하세요.')
    case 'pip_timeout':
      return t('설치 실패: 다운로드 시간이 초과되었습니다. 네트워크를 확인한 뒤 다시 시도하세요.')
    case 'pip_source_build':
      return t('설치 실패: 미리 빌드된 패키지를 받지 못해 소스 빌드를 중단했습니다. 네트워크를 확인한 뒤 다시 시도하세요.')
    case 'pip_cancelled':
      return t('설치를 취소했습니다')
    default:
      return status?.message || ''
  }
}
