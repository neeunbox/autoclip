// Behavior tests for the re-run line in every locale.

// rerun-line-i18n.test.cjs
;(() => {
const { test } = require('node:test')
const assert = require('node:assert/strict')
const fs = require('node:fs'), path = require('node:path')

// the count sits after a colon, so the sentence reads right for N=1 and N>1 in languages with plurals.
const KEY = '이번 재실행이 완료되었습니다. 이전에 완료되지 않은 버전 {{count}}개를 다시 시도할 수 있습니다.'
for (const lang of ['en', 'es', 'fr', 'pt', 'ru', 'id', 'tr', 'vi', 'de', 'it', 'pl', 'th', 'nl', 'uk', 'hi', 'ar']) {
  test(`R29 #443 ${lang}: the re-run line does not depend on singular/plural`, () => {
    const text = JSON.parse(fs.readFileSync(path.join(__dirname, `../src/i18n/locales/${lang}.json`), 'utf8'))[KEY]
    assert.ok(text, 'translated')
    assert.match(text, /:\s*\{\{count\}\}$/, 'count is a trailing label value, not inside a plural noun phrase')
  })
}
})()
