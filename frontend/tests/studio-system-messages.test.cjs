const {test}=require('node:test')
const assert=require('node:assert/strict')
const fs=require('node:fs'),path=require('node:path'),ts=require('typescript')
const { runInSandbox } = require('./vm-sandbox.cjs')
const React=require('react'),{renderToStaticMarkup}=require('react-dom/server'),{createInstance}=require('i18next')
const langs=['zh', 'zh-TW', 'en', 'ja', 'ko', 'es', 'pt', 'ru', 'fr', 'id', 'tr', 'vi', 'de', 'it', 'pl', 'th', 'nl', 'uk', 'hi', 'ar']
const catalogs=Object.fromEntries(langs.map(l=>[l,require('../src/i18n/locales/'+l+'.json')]))
const root=path.resolve(__dirname,'../src/features/studio')
function history(i18n){
 const exports={}
 const mocks={
  'react/jsx-runtime':require('react/jsx-runtime'),
  'react-i18next':{useTranslation:()=>({t:s=>i18n.t(s)})},
  '../../i18n':{t:s=>i18n.t(s),getLocale:()=>i18n.language},
  '../../ui':{Dialog:p=>React.createElement('section',null,p.children),ProgressLine:()=>null},
  'react-router-dom':{Link:p=>React.createElement('a',{href:p.to},p.children)},
  './outputVariantPublish':require('./load-ts.cjs').loadTs(path.join(root,'outputVariantPublish.ts')),
  './StudioDownloadLink':{default:()=>null},
 }
 runInSandbox(ts.transpileModule(fs.readFileSync(path.join(root,'ExportHistory.tsx'),'utf8'),{compilerOptions:{module:ts.ModuleKind.CommonJS,jsx:ts.JsxEmit.ReactJSX}}).outputText,{exports,require:id=>{assert.ok(mocks[id],id);return mocks[id]}})
 return exports.default
}
test('export history renders localized server warnings/restart errors in all eight languages, retaining source titles and unknown errors',async()=>{
 const i=createInstance();await i.init({resources:Object.fromEntries(langs.map(l=>[l,{translation:catalogs[l]}])),lng:'en',fallbackLng:'en',keySeparator:false,nsSeparator:false,interpolation:{escapeValue:false}})
 const History=history(i),title='원본에 오디오 트랙이 없어 이번 내보내기는 무음입니다.',unknown='decoder failed at frame 42'
 const base={title,draft_id:'draft-2',revision:2,created_at:'2026-09-25T00:00:00Z'}
 const table=JSON.parse(fs.readFileSync(path.resolve(__dirname,'../../backend/core/failure_messages.json'),'utf8'))
 const restart=table.service_restarted
 const jobs=[{...base,job_id:'ok',status:'completed',result:{warnings:[title]}},{...base,job_id:'restart',status:'failed',error:restart},{...base,job_id:'unknown',status:'failed',error:unknown}]
 for(const lang of langs){
  await i.changeLanguage(lang)
  const html=renderToStaticMarkup(React.createElement(History,{open:true,onClose(){},projectId:'p',jobs}))
  assert.ok(html.includes('/project/p/studio/draft-2?publish=ok'),lang+' publish link')
  assert.ok(html.includes('<b>'+title+'</b>'),lang+' source title preserved')
  assert.ok(html.includes(catalogs[lang][title]),lang+' warning')
  assert.ok(html.includes(catalogs[lang][restart].replaceAll("'", '&#x27;')),lang+' restart')
  assert.ok(html.includes(unknown),lang+' diagnostics preserved')
 }
})
test('all backend processing stages have translations in eight catalogs',()=>{
 const stages=["가져오기를 시작하지 못했습니다. 다시 시도해 주세요. 원본과 기존 내보내기는 보존됩니다.","제작을 시작하지 못했습니다. 다시 확인해 주세요. 원본과 기존 영상은 보존되었습니다.",'내보내기를 시작하지 못했습니다. 다시 시도해 주세요. 기존 영상은 보존되었습니다.','미디어 다운로드 중','理解画面','미디어 준비 중','적합한 제작 유형 확인 중','선택한 콘텐츠 제작 시작','콘텐츠 클립 제작 중','하이라이트 제작 중','홍보 영상 초안 제작 중','하이라이트 후보를 찾기 위해 영상 스캔 중','선택된 하이라이트의 시작과 끝 확인 중','홍보 영상 도입부와 초안 준비 중','하이라이트 초안 준비 중']
 for(const lang of langs)for(const stage of stages){assert.ok(catalogs[lang][stage],lang+stage);if((lang!=='ko'&&lang!=='zh'))assert.notEqual(catalogs[lang][stage],stage)}
})
test('source_blocked download hint matches the backend constant and is translated in eight catalogs',()=>{
 const src=fs.readFileSync(path.resolve(__dirname,'../../backend/utils/download_recovery.py'),'utf8')
 const hint=src.match(/^SOURCE_BLOCKED_HINT = ["']([^"']+)["']$/m)[1]
 for(const lang of langs){assert.ok(catalogs[lang][hint],lang);if((lang!=='ko'&&lang!=='zh'))assert.notEqual(catalogs[lang][hint],hint,lang)}
 const codes = require('./load-ts.cjs').loadTs(path.resolve(__dirname, '../src/analytics/failureCodes.ts'))
 assert.equal(codes.ERROR_CODE.test('source_blocked'), true)
})
test('source_too_short / source_no_audio messages match the backend constants and are translated in eight catalogs',()=>{
 const src=fs.readFileSync(path.resolve(__dirname,'../../backend/pipeline/media_precheck.py'),'utf8')
 const literal=name=>{const body=src.match(new RegExp('^'+name+' = \\(?\\n?([\\s\\S]*?)\\)?\\n(?=\\S)','m'))[1];return [...body.matchAll(/"([^"]+)"/g)].map(m=>m[1]).join('')}
 const messages=['TOO_SHORT_MESSAGE','NO_AUDIO_MESSAGE','NO_AUDIO_AFTER_SCREENING_MESSAGE','NO_AUDIO_VISUAL_MESSAGE'].map(literal)
 assert.equal(messages.length,4)
 for(const message of messages){assert.ok(message.length>20,message);for(const lang of langs){assert.ok(catalogs[lang][message],lang+message);if((lang!=='ko'&&lang!=='zh'))assert.notEqual(catalogs[lang][message],message,lang)}}
 const codes = require('./load-ts.cjs').loadTs(path.resolve(__dirname, '../src/analytics/failureCodes.ts'))
 assert.equal(codes.ERROR_CODE.test('source_too_short') && codes.ERROR_CODE.test('source_no_audio'), true)
})
test('restart recovery uses the catalog sentence and every locale still translates it',()=>{
 const src=fs.readFileSync(path.resolve(__dirname,'../../backend/services/studio/store.py'),'utf8')
 const table=JSON.parse(fs.readFileSync(path.resolve(__dirname,'../../backend/core/failure_messages.json'),'utf8'))
 const restart=table.service_restarted
 assert.match(src,/RESTART_MESSAGE = sentence\('service_restarted'\)/)
 const retired=['서비스가 다시 시작되었습니다. 이 버전을 다시 시도해 주세요.','서비스가 다시 시작되었습니다. 표지를 다시 생성해 주세요.','서비스가 다시 시작되었습니다. 다시 내보내 주세요.','서비스가 다시 시작되었습니다. 분석을 다시 시도해 주세요.','서비스가 다시 시작되었습니다. 다시 생성해 주세요.']
 for(const key of retired)assert.equal(src.includes(`'${key}'`),false,key)
 for(const lang of langs){
  assert.ok(catalogs[lang][restart],lang+restart)
  if(lang!=='zh'&&lang!=='ko')assert.notEqual(catalogs[lang][restart],restart,lang)
  for(const key of retired)assert.ok(catalogs[lang][key],lang+key)
 }
 assert.ok(catalogs.zh['다시 생성'])
 const codes = require('./load-ts.cjs').loadTs(path.resolve(__dirname, '../src/analytics/failureCodes.ts'))
 assert.equal(codes.ERROR_CODE.test('service_restarted'), true)
 assert.ok(fs.readFileSync(path.resolve(__dirname, '../../scripts/ingest_app_feedback.py'), 'utf8').includes('error_code_pattern'))
})
test('Studio progress messages, including transcription progress, are translated in eight catalogs (RC156 #14)',()=>{
 const src=fs.readFileSync(path.resolve(__dirname,'../../backend/services/pipeline_adapter_parts/progress_mirror.py'),'utf8')
 const transcribing=src.match(/^STUDIO_TRANSCRIBING_MESSAGE = ["'](.+)["']$/m)[1]
 const production=src.match(/^STUDIO_PRODUCTION_MESSAGE = ["'](.+)["']$/m)[1]
 const jobs=fs.readFileSync(path.resolve(__dirname,'../../backend/services/studio/jobs.py'),'utf8')
 const keys=[transcribing,production,'게시용 영상 렌더링 중','영상 버전 다시 시도 중','오디오와 영상 합치는 중']
 for(const key of keys.slice(1))assert.ok(jobs.includes(`'${key}'`)||jobs.includes(`"${key}"`),key)
 for(const lang of langs)for(const key of keys){assert.ok(catalogs[lang][key],lang+key);if(lang!=='zh'&&lang!=='ko')assert.notEqual(catalogs[lang][key],key,lang+key)}
})
test('model-call environment failures are one fixed sentence translated in eight catalogs (RC156 c5)',()=>{
 const table=JSON.parse(fs.readFileSync(path.resolve(__dirname,'../../backend/core/failure_messages.json'),'utf8'))
 const messages=['llm_auth_invalid','connection','timeout','rate_limited'].map(code=>table[code])
 assert.equal(messages.length, 4)
 assert.equal(table.llm_auth_invalid, table.invalid_key)
 for(const lang of langs)for(const key of messages){assert.ok(catalogs[lang][key],lang+key);if(lang!=='zh'&&lang!=='ko')assert.notEqual(catalogs[lang][key],key,lang+key);assert.ok(!/Connection error|timed out/i.test(catalogs[lang][key]),lang)}
})