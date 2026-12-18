const { test } = require('node:test')
const assert = require('node:assert/strict')
const fs = require('node:fs')
const path = require('node:path')
const { runInSandbox } = require('./vm-sandbox.cjs')
const ts = require('typescript')
const { createInstance } = require('i18next')
const root = path.join(__dirname, '../src/i18n')
const langs = ['zh','zh-TW','en','ja','ko','es','pt','ru','fr','id','tr','vi','de','it','pl','th','nl','uk','hi','ar','fa']
const catalogs = Object.fromEntries(langs.map(l => [l, JSON.parse(fs.readFileSync(path.join(root, 'locales', l + '.json'), 'utf8'))]))
test('locale JSON objects have no duplicate keys', () => {
  for (const lang of langs) {
    const source = ts.parseJsonText(lang + '.json', fs.readFileSync(path.join(root, 'locales', lang + '.json'), 'utf8'))
    function visit(node) {
      if (ts.isObjectLiteralExpression(node)) {
        const keys = node.properties.map(property => property.name.text)
        assert.equal(new Set(keys).size, keys.length, `${lang}: duplicate JSON keys`)
      }
      ts.forEachChild(node, visit)
    }
    visit(source)
  }
})
function loadResolver(storage) {
  const code = ts.transpileModule(fs.readFileSync(path.join(root, 'language.ts'), 'utf8'), {compilerOptions: {module: ts.ModuleKind.CommonJS}}).outputText
  const module = {exports:{}}
  runInSandbox(code, {module, exports:module.exports, localStorage:storage})
  return module.exports
}
test('locale detection respects saved preference, regional variants and ordered system languages', () => {
  const {resolveLanguage} = loadResolver({getItem:()=>null})
  assert.equal(resolveLanguage('fr', ['es-MX']), 'fr')
  for (const tag of ['es-MX','es-419','es-ES']) assert.equal(resolveLanguage('system', [tag]), 'es')
  for (const tag of ['pt-BR','pt-PT']) assert.equal(resolveLanguage(null, [tag]), 'pt')
  assert.equal(resolveLanguage(null, ['sv-SE', 'ru-RU', 'en']), 'ru')
  assert.equal(resolveLanguage('__proto__', ['zh-TW']), 'zh-TW')
  for (const tag of ['zh-TW','zh-HK','zh-MO','zh-Hant','zh-Hant-TW','zh_TW']) assert.equal(resolveLanguage(null, [tag]), 'zh-TW')
  for (const tag of ['zh-CN','zh-SG','zh-Hans','zh']) assert.equal(resolveLanguage(null, [tag]), 'zh')
  assert.equal(resolveLanguage(null, ['de-DE']), 'de')
  assert.equal(resolveLanguage(null, ['id-ID']), 'id')
  assert.equal(resolveLanguage(null, ['tr-TR']), 'tr')
  assert.equal(resolveLanguage(null, ['vi-VN']), 'vi')
  assert.equal(resolveLanguage(null, ['it-IT']), 'it')
  assert.equal(resolveLanguage(null, ['pl-PL']), 'pl')
  assert.equal(resolveLanguage(null, ['th-TH']), 'th')
  assert.equal(resolveLanguage(null, ['nl-NL']), 'nl')
  assert.equal(resolveLanguage(null, ['uk-UA']), 'uk')
  assert.equal(resolveLanguage(null, ['hi-IN']), 'hi')
  assert.equal(resolveLanguage(null, ['ar-SA']), 'ar')
  assert.equal(resolveLanguage(null, ['fa-IR']), 'fa')
  assert.equal(resolveLanguage(null, ['sv-SE']), 'en')
})
test('unavailable or corrupt storage falls back to system language', () => {
  assert.equal(loadResolver({getItem:()=>{throw Error('denied')}}).readPreference(), 'system')
  assert.equal(loadResolver({getItem:()=> 'unknown'}).readPreference(), 'system')
  assert.equal(loadResolver({getItem:()=> 'ko'}).readPreference(), 'ko')
})
test('every catalog covers exactly the same messages and preserves interpolation variables', () => {
  const keys = Object.keys(catalogs.zh).sort()
  const placeholders = s => [...s.matchAll(/{{\s*([^}]+)\s*}}/g)].map(m=>m[1]).sort()
  for (const lang of langs) {
    assert.deepEqual(Object.keys(catalogs[lang]).sort(), keys, lang)
    for (const key of keys) {
      assert.ok(catalogs[lang][key].trim(), `${lang}: ${key}`)
      assert.deepEqual(placeholders(catalogs[lang][key]), placeholders(catalogs.zh[key]), `${lang}: ${key}`)
    }
  }
})
test('language changes update lookups without changing interpolated user content', async () => {
  const instance=createInstance()
  await instance.init({resources:Object.fromEntries(langs.map(l=>[l,{translation:catalogs[l]}])),lng:'en',fallbackLng:'en',keySeparator:false,nsSeparator:false,interpolation:{escapeValue:false}})
  assert.equal(instance.t('내 프로젝트'), 'My projects')
  const userTitle='<img src=x> 원본 제목 & título'
  for (const lang of langs) {
    await instance.changeLanguage(lang)
    assert.equal(instance.t('내 프로젝트'), catalogs[lang]['내 프로젝트'])
    assert.ok(instance.t('{{value1}} 삭제 완료', {value1:userTitle}).includes(userTitle))
    for (const count of [0,1,2,5,21]) assert.ok(instance.t('클립: {{count}}',{count}).includes(String(count)))
  }
})
test('every static translation call has a catalog entry', () => {
  const scan = dir => fs.readdirSync(dir, {withFileTypes:true}).flatMap(e => e.isDirectory() ? scan(path.join(dir,e.name)) : /\.tsx?$/.test(e.name) ? [path.join(dir,e.name)] : [])
  for(const file of scan(path.join(__dirname,'../src'))) {
    const source=ts.createSourceFile(file,fs.readFileSync(file,'utf8'),ts.ScriptTarget.Latest,true)
    function visit(node){
      if(ts.isCallExpression(node)&&node.expression.getText(source)==='t'&&node.arguments.length&&ts.isStringLiteral(node.arguments[0])){
        const key=node.arguments[0].text
        assert.ok(Object.hasOwn(catalogs.zh,key),file+': '+key)
      }
      ts.forEachChild(node,visit)
    }
    visit(source)
  }
})

test('Studio result states translate on language changes while retaining titles and version numbers', async () => {
  const instance=createInstance()
  await instance.init({resources:Object.fromEntries(langs.map(l=>[l,{translation:catalogs[l]}])),lng:'en',fallbackLng:'en',keySeparator:false,nsSeparator:false,interpolation:{escapeValue:false}})
  const sourceTitle='벽에 붙어 코너 돌기 <V2> & café'
  const states=['초안 · 내보내기 전','排队中','내보내는 중','내보내기 완료 · 다운로드 가능','내보내기 실패','수정됨 · 다시 내보내기 필요','내보내기 기록','이 버전 게시']
  for(const lang of langs) {
    await instance.changeLanguage(lang)
    for(const state of states) {
      assert.ok(Object.hasOwn(catalogs[lang],state), `${lang}: ${state}`)
      assert.equal(instance.t(state),catalogs[lang][state])
      if(lang!=='zh'&&lang!=='ko') assert.notEqual(instance.t(state),state)
    }
    assert.ok(instance.t('{{title}} 미리보기',{title:sourceTitle}).includes(sourceTitle))
    assert.ok(instance.t('내보낸 영상 V{{revision}}',{revision:12}).includes('V12'))
    assert.ok(instance.t('장면 {{count}}개',{count:3}).includes('3'))
  }
})

test('Studio UI has no untranslated static Chinese JSX or template strings', () => {
  const studio=path.join(__dirname,'../src/features/studio')
  for(const name of fs.readdirSync(studio).filter(n=>n.endsWith('.tsx'))) {
    const file=path.join(studio,name), source=ts.createSourceFile(file,fs.readFileSync(file,'utf8'),ts.ScriptTarget.Latest,true,ts.ScriptKind.TSX)
    function visit(node) {
      if(ts.isJsxText(node)) assert.ok(!/[\u4e00-\u9fff]/.test(node.text),`${name}: untranslated JSX ${node.text}`)
      if(ts.isJsxAttribute(node)&&node.initializer&&ts.isStringLiteral(node.initializer)) assert.ok(!/[\u4e00-\u9fff]/.test(node.initializer.text),`${name}: untranslated attribute ${node.initializer.text}`)
      if(ts.isTemplateExpression(node)) assert.ok(!/[\u4e00-\u9fff]/.test(node.head.text+node.templateSpans.map(s=>s.literal.text).join('')),`${name}: use interpolation for translated templates`)
      ts.forEachChild(node,visit)
    }
    visit(source)
  }
})

test('Studio dynamic label maps and validation messages have translations in all eight catalogs', () => {
  for(const name of ['types.ts','titlePresets.ts','PlanSummary.tsx']) {
    const file=path.join(__dirname,'../src/features/studio',name),source=ts.createSourceFile(file,fs.readFileSync(file,'utf8'),ts.ScriptTarget.Latest,true)
    function visit(node) {
      if(ts.isStringLiteral(node)&&/[\u4e00-\u9fff]/.test(node.text)&&!['简体中文','日本語'].includes(node.text)) {
        for(const lang of langs) {
          assert.ok(Object.hasOwn(catalogs[lang],node.text),`${name}: ${lang}: ${node.text}`)
          if(lang!=='zh'&&lang!=='zh-TW') assert.notEqual(catalogs[lang][node.text],node.text,`${lang}: ${node.text}`)
        }
      }
      ts.forEachChild(node,visit)
    }
    visit(source)
  }
})

test('feedback dialog discloses developer delivery in every locale', () => {
  const key = '내용과 연락처는 개발자에게 전송되며, 답장과 GitHub Issue 작성에 사용됩니다.'
  for (const lang of langs) {
    assert.ok(Object.hasOwn(catalogs[lang], key), `${lang}: ${key}`)
    assert.ok(catalogs[lang][key].trim(), `${lang}: ${key}`)
  }
  assert.ok(catalogs.zh[key].includes('GitHub Issue'))
  assert.ok(catalogs.en[key].includes('GitHub Issue'))
})

test('reverted caption-correction copy stays out while diagnostics copy stays in every locale', () => {
  const kept = [
    'settings.diagnostics.report',
    'settings.diagnostics.report_hint',
    '이번 오류 정보를 모아 경험을 개선합니다. 설정에서 끌 수 있습니다.',
    '이번에는 자동으로 보내지 않습니다. 설정에서 켤 수 있습니다.',
    'settings.diagnostics.clip',
    'settings.diagnostics.clip_hint',
    'settings.diagnostics.original',
    'settings.diagnostics.original_hint',
    'settings.diagnostics.privacy', 'settings.diagnostics.privacy_use', 'settings.diagnostics.privacy_content', 'settings.diagnostics.privacy_video', 'settings.diagnostics.privacy_stop',
    '진단 보내기',
    '보낼 내용을 확인하세요. 이번 한 번의 소재는 직접 선택하기 전에는 포함되지 않습니다. 안내를 확인한 뒤의 자동 전송에서 로컬 영상은 압축한 짧은 조각을 보냅니다. 원본 전체는 기본으로 꺼져 있습니다. 영상 링크는 정리한 링크만 보내고, 받아 둔 영상은 보내지 않습니다. 업로드된 진단은 14일 후 자동으로 삭제됩니다. 문제를 조사하고 제품을 개선하기 위한 것이며 모델 학습에는 쓰지 않습니다.',
    '압축한 약 60초 (실패 시각이 있으면 그 주변)',
    '로컬 영상은 실패 지점 근처를 압축한 짧은 조각을 기본적으로 보냅니다. 실패 시각이 없으면 앞부분 약 60초입니다. 조각에는 사적인 내용이 들어 있을 수 있습니다. 원본 전체는 직접 켜기 전에는 보내지 않습니다. 영상 링크로 시작한 경우에는 정리한 링크만 보내고, 받아 둔 영상은 보내지 않습니다. 자막 본문은 자동으로 보내지 않습니다.',
    '원본 전체 (이번에는 체크 필요)',
    '자막 텍스트 (선택하기 전에는 보내지 않음)',
    '이 컴퓨터에 저장',
    '이 컴퓨터에 저장했습니다.',
    '진단을 대기열에 넣었습니다',
    '진단을 보내지 못했습니다',
    '업로드를 취소했습니다',
    '올린 진단 삭제',
    '이후 실패에도 민감 정보를 뺀 진단을 자동으로 보내기',
    '이 옵션을 켠 뒤의 새 실패에만 적용됩니다. 이전 실패는 보내지 않습니다.',
    'settings.diagnostics.disabled',
    '내용을 확인하고 보내기',
    '이 실패에는 연결할 시도 번호가 없습니다. 피드백은 여전히 보낼 수 있습니다.',
    '진단과 함께 보낼 항목',
    'API 키, 자막 본문, 프로젝트 이름, 개인 경로는 포함하지 않습니다. 자동으로 보내는 것은 민감 정보를 뺀 진단입니다. 원본 전체와 짧은 조각은 따로 끌 수 있습니다.',
    '진단 설정을 저장하지 못했습니다. 다시 시도하세요.',
  ]
  const removed = [
    '자막 번역이 아직 끝나지 않았습니다. 확인한 뒤 게시하세요',
    '자막 번역을 마쳤고 간단한 꾸밈을 사용했습니다',
    '끝부분이 온전한지 확인이 필요합니다. 마지막 구간을 미리 보세요',
    '자막 번역만 다시 시도',
    '번역을 보충한 뒤 저장하고 다시 내보내세요. 기존 완성 영상은 유지됩니다.',
    '문장별 교정',
    '번역이 모두 채워져도 뜻이 맞는다는 보장은 없습니다. 수정한 뒤 저장하고 다시 내보내세요.',
    '자막 문장 선택',
    '원문 문장',
    '이 문장 자막 수정',
    '자막은 비워 둘 수 없습니다',
    '직접 수정한 내용은 초안과 함께 저장되며 다른 문장을 보충 번역해도 유지됩니다.',
    '원문 문장 듣기',
    '이 문장 다시 번역',
    '초안이 수정되어 늦게 온 번역 결과를 적용하지 않았습니다. 다시 시도하세요',
    '원본 자막이나 선택 구간이 바뀌었습니다. 직접 수정한 내용을 확인한 뒤 다시 시도하세요',
    '자막 문장이 없습니다',
    '이 문장을 다시 번역하지 못했습니다. 기존 자막은 유지되었습니다. 잠시 후 다시 시도하세요',
  ]
  for (const lang of langs) {
    for (const key of kept) assert.ok(Object.hasOwn(catalogs[lang], key) && catalogs[lang][key].trim(), `${lang}: ${key}`)
    for (const key of removed) assert.equal(Object.hasOwn(catalogs[lang], key), false, `${lang}: ${key}`)
  }
})

test('feedback disclosure tells every locale that send goes through PostHog', () => {
  const keys = [
    '받았습니다. 이 내용은 먼저 PostHog로 전달된 뒤 GitHub에 공개됩니다.',
    '보내면 먼저 PostHog로 간 뒤 GitHub에 공개됩니다. 이메일은 공개되지 않습니다.',
    '연락처(선택, 이메일. PostHog로만 전달되며 공개되지 않습니다)',
    '앱에서 한 줄만 적으면 됩니다. 먼저 PostHog로 전달되고, 문제는 GitHub Issue, 아이디어는 Discussions로 갑니다.',
  ]
  for (const key of keys) {
    for (const lang of langs) {
      assert.ok(Object.hasOwn(catalogs[lang], key), `${lang}: ${key}`)
      assert.ok(catalogs[lang][key].includes('PostHog'), `${lang}: ${key}`)
    }
  }
})
