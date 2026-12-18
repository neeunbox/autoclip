type TFn = (key: string) => string

/** zh source string doubles as the i18n key (8 locales). */
const WHISPER_DOWNLOAD_FAILED = 'Whisper 모델 다운로드에 실패했습니다. 네트워크를 확인한 뒤 설정 → 기본 모델 → 음성을 자막으로에서 다시 다운로드하거나 다운로드 소스를 hf-mirror 미러로 바꾸세요.'

/** pick translated copy by the stable backend errorCode; legacy rows keep errorMessage.*/
export function whisperModelErrorText(t: TFn, model: { errorCode?: string | null; errorMessage?: string | null }): string {
  if (model.errorCode === 'whisper_download_failed') return t(WHISPER_DOWNLOAD_FAILED)
  return model.errorMessage || ''
}
