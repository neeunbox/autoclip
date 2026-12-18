const { test } = require('node:test')
const assert = require('node:assert/strict')
const fs = require('node:fs')
const path = require('node:path')
const { loadTs } = require('./load-ts.cjs')

const read = rel => fs.readFileSync(path.join(__dirname, '..', rel), 'utf8')

test('ExportCover maps frame_sending_disabled to opt-out notice instead of image failure', () => {
  const src = read('src/features/studio/ExportCover.tsx')
  assert.match(src, /export function coverWarningMessage\(/)
  const mod = loadTs(path.join(__dirname, '../src/features/studio/ExportCover.tsx'), {
    react: {},
    antd: { message: {} },
    '../../i18n': { t: s => s },
    '../../publish/coverApi': { coverApi: {} },
    '../../services/api': { default: { defaults: { baseURL: '' } } },
    '../../ui': { Btn: () => null, Dialog: () => null },
    './api': { exportCoverSlot: () => 'douyin', studioApi: {} },
    './nativeDownload': { isDesktopDownload: () => false, saveLocalFile: async () => {} },
  })
  assert.equal(mod.coverWarningMessage('frame_sending_disabled'), '참고 프레임 전송이 꺼져 있어 로컬 레이아웃 커버를 사용 중입니다.')
  assert.ok(!mod.coverWarningMessage('frame_sending_disabled').includes('이미지 생성에 실패'))
  assert.equal(mod.coverWarningMessage('needs_source_validation'), '현재는 프레임 커버입니다')
  assert.equal(mod.coverWarningMessage('text_mismatch'), '생성 이미지의 제목 확인에 통과하지 못해 로컬 레이아웃으로 바꿨습니다.')
  assert.equal(mod.coverWarningMessage('image_service_unavailable'), '이미지 생성에 실패해 로컬 레이아웃이나 영상 프레임으로 바꿨습니다.')
  assert.equal(mod.coverWarningMessage(undefined), '')
})

test('StudioEditor uses one-step Export MP4 auto-save without duplicating legacy already-rendered descriptions', () => {
  const editorSrc = read('src/features/studio/StudioEditor.tsx') + '\n' + read('src/features/studio/editor/useEditorExport.ts')
  assert.match(editorSrc, /const exportAndSaveMp4 = useCallback\(async/)
  assert.doesNotMatch(editorSrc, /현재 버전은 렌더링이 완료되어 다운로드할 수 있습니다\./)
})

test('StudioResults keeps same-source remake entry after leaving or restarting', () => {
  const resultsSrc = read('src/features/studio/StudioResults.tsx')
  assert.doesNotMatch(resultsSrc, /const showMorePlatform = viewedProject === project\.id/)
  assert.match(resultsSrc, /const showMorePlatform = automatic && genDone && !bannerDismissed && !morePlatformBannerSeen\(\)/)
  assert.match(resultsSrc, /canRemake && <Btn[^>]+onClick=\{\(\) => openRemake\([^\n]+\)\}>\{t\('다시 만들기'\)\}/)
})

test('StudioResults hides Export History button on automatic projects and keeps count on manual projects', () => {
  const resultsSrc = read('src/features/studio/StudioResults.tsx')
  assert.match(resultsSrc, /const completedExportCount = \(workspace\.jobs \|\| \[\]\)\.filter\(j => j\.status === 'completed'\)\.length/)
  assert.ok(resultsSrc.includes('{!automatic && completedExportCount > 0 && <Btn size="sm" onClick={()=>setHistory(true)}>{t("내보내기 기록")} <span className="ac-mono">{completedExportCount}</span></Btn>}'))
})
