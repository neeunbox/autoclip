/** 분석할 자막 없음: 프런트가 「설정 → 전사」를 열지, 어떤 설명으로 바꿀지 결정하는 데 사용. */
export type SubtitleFailureKind =
  | 'whisper_not_installed'
  | 'whisper_install_failed'
  | 'transcription_empty'
  | 'subtitle_setup'
  | 'subtitle_unknown'

const CODES = new Set<SubtitleFailureKind>([
  'whisper_not_installed',
  'whisper_install_failed',
  'transcription_empty',
  'subtitle_setup',
  'subtitle_unknown',
])

function mentionsSubtitle(text: string): boolean {
  return /字幕|转写|Whisper|whisper|자막|전사/.test(text)
}

/**
  * error_code가 있으면 그것을 기준으로 함. 구버전은 「분석할 자막 없음…로컬 전사가 결과를 생성하지 못함」 한 문장만 저장했으므로,
  * 그 경우 subtitle_unknown을 반환하고, 상세 페이지가 현재 Whisper 상태를 한 번 더 물어볼 수 있음.
 */
export function classifySubtitleFailure(error?: string | null, code?: string | null): SubtitleFailureKind | null {
  if (code && CODES.has(code as SubtitleFailureKind)) return code as SubtitleFailureKind
  // 원본 영상이 너무 짧거나 오디오 트랙이 없는 것은 소재 자체의 문제라 전사 설정으로 해결되지 않음(RC156 #10 #11).
  if (code === 'source_too_short' || code === 'source_no_audio' || code === 'source_unreadable') return null
  const text = error || ''
  // 타임라인이 비면 자막 축을 언급하지만, 다음 단계는 Whisper 설치가 아님(#182).
  if (code === 'timeline_empty' || text.includes('时间线提取为空') || text.includes('时间线为空') || text.includes('타임라인 추출 결과가 비어') || text.includes('타임라인이 비어')) return null
  if (!text || !mentionsSubtitle(text)) return null
  if (text.includes('上次安装没有成功') || text.includes('安装没有成功') || text.includes('지난 설치가 성공하지 못했') || text.includes('설치가 성공하지 못했')) return 'whisper_install_failed'
  if (text.includes('还没安装') || text.includes('运行时未安装') || text.includes('没有可用的语音识别') || text.includes('아직 설치되지 않았') || text.includes('런타임이 설치되지 않았') || text.includes('사용 가능한 음성 인식')) {
    return 'whisper_not_installed'
  }
  if (
    text.includes('没有生成可用字幕')
    || text.includes('未识别出任何语音')
    || text.includes('没有从这段视频')
    || text.includes('쓸 수 있는 자막')
    || text.includes('음성을 인식하지 못했')
    || text.includes('사용 가능한 음성')
  ) {
    return 'transcription_empty'
  }
  if (text.includes('本地转写没有生成结果') || text.includes('로컬 전사가 결과를 생성하지 못')) return 'subtitle_unknown'
  // Cloud transcription uses the same settings path, but it is not a local Whisper install.
  if (text.includes('云端转写') || text.includes('클라우드 전사')) return null
  if (text.includes('没有字幕可分析') || text.includes('设置 → 语音识别') || text.includes('设置 → 转写') || text.includes('设置 → 默认模型 → 语音转字幕') || text.includes('분석할 자막이 없습니다') || text.includes('설정 → 음성 인식') || text.includes('설정 → 전사') || text.includes('설정 → 기본 모델 → 음성을 자막으로')) {
    return 'subtitle_setup'
  }
  // 가져오기 관문의 옛 문구는 「자막 파일이 존재하지 않음」뿐임. Whisper 상태가 없으므로 상세 페이지가 현재 설치 상황을 한 번 더 물어봄(#186).
  if (text.includes('字幕文件不存在') || text.includes('자막 파일이 존재하지 않')) return 'subtitle_unknown'
  return null
}
