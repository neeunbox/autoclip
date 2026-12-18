const {test}=require('node:test')
const assert=require('node:assert/strict')
const fs=require('node:fs'),path=require('node:path'),Module=require('node:module'),ts=require('typescript')
const file=path.resolve(__dirname,'../src/features/studio/packagingLabel.ts'),m=new Module(file,module)
m.require=name=>name==='../../i18n'?{t:value=>value}:require(name)
m._compile(ts.transpileModule(fs.readFileSync(file,'utf8'),{compilerOptions:{module:ts.ModuleKind.CommonJS,target:ts.ScriptTarget.ES2020}}).outputText,file)
const pack={template:'interview_zh',audience_language:'zh',source_language:'en',burned_captions:false,fallback:true,cues:[]}
test('missing or original-only captions never advertise bilingual captions',()=>{
 assert.equal(m.exports.packagingLabel(pack),'인터뷰형')
 assert.equal(m.exports.packagingLabel({...pack,cues:[{text:'Original source',original:''}]}),'인터뷰형')
 assert.equal(m.exports.packagingLabel({...pack,cues:[{text:'Untranslated source',original:'Original source'}]}),'인터뷰형')
 assert.equal(m.exports.packagingLabel({...pack,cues:[{text:'译文',original:'Original source'}]}),'인터뷰형 · 중영 자막')
 assert.equal(m.exports.packagingLabel({...pack,source_language:'other',cues:[{text:'译文',original:'日本語'}]}),'인터뷰형')
})
test('fallback hint distinguishes usable captions from an empty old package',()=>{
 assert.equal(m.exports.packagingFallbackHint(pack),'꾸밈이 미완성이며 현재 자막을 사용할 수 없습니다')
 assert.equal(m.exports.packagingFallbackHint({...pack,cues:[{text:'자막',original:''}]}),'꾸밈은 미완성이지만 사용 가능한 자막은 유지했습니다')
 assert.equal(m.exports.packagingFallbackHint({...pack,fallback:false}),'')
})

test('caption-free visual highlights do not claim missing requested subtitles',()=>{
 assert.equal(m.exports.packagingFallbackHint({...pack,source_language:'other'},[],false),'')
 assert.equal(m.exports.packagingFallbackHint(pack,[],true),'꾸밈이 미완성이며 현재 자막을 사용할 수 없습니다')
})
test('R11: captions switched off never claims captions were kept, even when recovered or burned',()=>{
 assert.equal(m.exports.packagingFallbackHint(pack,['꾸밈을 완전히 만들지 못해 원본 자막을 사용합니다'],false),'')
 assert.equal(m.exports.packagingFallbackHint({...pack,burned_captions:true},[],false),'')
 assert.equal(m.exports.packagingFallbackHint({...pack,cues:[{text:'자막',original:''}]},[],false),'')
})
test('bilingual label respects captions_enabled (r12 #23): same packaging on/off',()=>{
 const p={...pack,cues:[{text:'译文',original:'Original source'}]}
 assert.equal(m.exports.packagingLabel({...p,captions_enabled:true}),'인터뷰형 · 중영 자막')
 assert.equal(m.exports.packagingLabel({...p,captions_enabled:false}),'인터뷰형')
})
test('partial styling reports the actual caption recovery',()=>{
 const hint = m.exports.packagingFallbackHint
 assert.equal(hint({...pack,fallback_captions:'source',cues:[{text:'Source'}]}),'스타일을 완성하지 못했습니다. 원문 자막은 유지되었으며 번역은 없습니다.')
 assert.equal(hint({...pack,fallback_captions:'translated',cues:[{text:'译文'}]}),'스타일을 완성하지 못했습니다. 번역 자막은 유지되었습니다.')
})
