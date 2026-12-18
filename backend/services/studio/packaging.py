"""Generate automatic template packaging for one draft: title, captions, nameplates, tags.

One text-model call per piece of content and audience language. Only the subtitle rows the draft
uses are sent (the same boundary as render-time translation). Every field returned by the model is
validated; anything malformed falls back to the source subtitles and the draft title so output is
never blocked on packaging.
"""
from __future__ import annotations

import logging
import re
import time
from contextlib import nullcontext
from collections.abc import Callable
from typing import Any

from backend.core.job_budget import (JobDurationExceeded, budget_expired, clip_job_active,
                                     clip_job_read_timeout, clip_step_budget)
from backend.core.llm_stream import buffered_completion
from backend.core.project_cancellation import JobStopped, ProjectDeleted, ServiceRestarted, checkpoint
from backend.services.studio.emoji_topics import TOPICS
from backend.services.studio.languages import (
    LANGUAGE_NAMES,
    SUPPORTED_LANGUAGES,
    TITLE_LIMITS as TITLE_LIMIT,
    is_foreign_script_for,
    resolve_output_language,
    wrap_mode_for,
)
from backend.services.studio.models import Packaging

logger = logging.getLogger(__name__)

PACKAGING_BUDGET_SEC = 300
TRANSLATION_RESERVE_SEC = 60
FIRST_STRUCTURED_LIMIT_SEC = 120

CJK = re.compile(r'[㐀-鿿]')
KANA = re.compile(r'[぀-ヿ]')
HANGUL = re.compile(r'[\uAC00-\uD7AF\u1100-\u11FF\u3130-\u318F]')
CYRILLIC = re.compile(r'[\u0400-\u04FF]')
# Ukrainian-specific Cyrillic letters (Є І Ї Ґ) distinguish Ukrainian from Russian.
UKRAINIAN = re.compile(r'[\u0404\u0406\u0407\u0454\u0456\u0457\u0490\u0491]')
ARABIC_SCRIPT = re.compile(r'[\u0600-\u06FF\u0750-\u077F\uFB50-\uFDFF\uFE70-\uFEFF]')
# Persian-specific letters/digits (پ چ ژ گ ک ی ۀ ۰-۹) distinguish Farsi from Arabic (which uses ي/ك/ة).
PERSIAN = re.compile(r'[\u067E\u0686\u0698\u06AF\u06A9\u06CC\u06C0\u06F0-\u06F9]')
DEVANAGARI = re.compile(r'[\u0900-\u097F]')
THAI = re.compile(r'[\u0E00-\u0E7F]')


def foreign_for(audience: str, text: str) -> bool:
    """Text an English-platform viewer cannot read: non-Latin scripts."""
    if audience != 'en' or not text:
        return False
    return is_foreign_script_for('en', text)



def _term_present(term: str, text: str) -> bool:
    return bool(re.search(r'(?<![A-Za-z0-9_])' + re.escape(term) + r'(?![A-Za-z0-9_])', text, re.IGNORECASE))


def _protected_terms(draft: dict[str, Any], lines: list[dict[str, Any]], audience: str) -> list[str]:
    # A mixed Chinese title already retains terms the editor chose not to translate.
    # Protect only those also present as complete words in the actual source rows;
    # never infer a person's identity or force an English headline to remain English.
    title = str(draft.get('title') or '')
    if audience != 'zh' or not CJK.search(title):
        return []
    source = ' '.join(str(line.get('text') or '') for line in lines)
    return list(dict.fromkeys(term for term in re.findall(r'[A-Z][A-Za-z0-9_+-]{1,39}', title)
                             if _term_present(term, source)))


def _check_preserved_terms(source: str, target: str, terms: list[str]) -> None:
    if any(_term_present(term, source) and not _term_present(term, target) for term in terms):
        # Keep source words out of log messages; the model receives the separate term list.
        raise ValueError('translation changed a protected original name or term')


def _items(value) -> list[dict]:
    # Model lists sometimes hold bare strings or come back as one object: keep only the objects.
    return [item for item in value if isinstance(item, dict)] if isinstance(value, list) else []
LATIN = re.compile(r'[A-Za-z]')
_LATIN_UNIQUE_RE = {
    'vi': re.compile(r'[ăđơưĂĐƠƯạảấầẩẫậắằẳẵặẹẻẽếềểễệỉịọỏốồổỗộớờởỡợụủứừửữựỳỷỹỵ]'),
    'tr': re.compile(r'[ğşĞŞıİ]'),
    'pl': re.compile(r'[ąćęłńśźżĄĆĘŁŃŚŹŻ]'),
    'pt': re.compile(r'[ãõÃÕ]'),
    'es': re.compile(r'[ñÑ¿¡]'),
    'de': re.compile(r'[ß]'),
}
_LATIN_STOPWORDS: dict[str, frozenset[str]] = {
    'en': frozenset({
        'the', 'and', 'that', 'this', 'with', 'for', 'are', 'was', 'were', 'have', 'has',
        'from', 'they', 'their', 'what', 'about', 'which', 'when', 'will', 'your', 'just',
        'like', 'into', 'than', 'them', 'then', 'would', 'could', 'should', 'because',
    }),
    'pt': frozenset({
        'não', 'nao', 'você', 'voce', 'vocês', 'voces', 'para', 'com', 'uma', 'que', 'como',
        'isso', 'está', 'esta', 'aqui', 'então', 'entao', 'muito', 'mais', 'também', 'tambem',
        'fazer', 'porque', 'gente', 'são', 'sao', 'tudo', 'esse', 'essa', 'pelo', 'pela',
        'sobre', 'quando', 'onde', 'quem', 'nosso', 'nossa', 'hoje', 'vai', 'ótimo', 'otimo',
    }),
    'es': frozenset({
        'los', 'las', 'una', 'unos', 'unas', 'por', 'con', 'para', 'como', 'pero', 'más',
        'mas', 'esto', 'esta', 'estos', 'estas', 'también', 'tambien', 'todo', 'todos', 'muy',
        'sobre', 'cuando', 'donde', 'quien', 'porque', 'tiene', 'puede', 'hacer', 'están',
        'aqui', 'aquí', 'ahora', 'entonces', 'bueno', 'gracias', 'hola', 'del', 'español',
    }),
    'fr': frozenset({
        'les', 'des', 'une', 'dans', 'pour', 'avec', 'sur', 'pas', 'plus', 'mais', 'vous',
        'nous', 'cette', 'tout', 'tous', 'sont', 'être', 'etre', 'avoir', 'faire', 'comme',
        'très', 'tres', 'aussi', 'bien', 'donc', 'alors', 'merci', 'bonjour', 'notre', 'votre',
        'aujourd', 'allons', 'parler',
    }),
    'de': frozenset({
        'der', 'die', 'das', 'und', 'nicht', 'ein', 'eine', 'ich', 'sie', 'wir', 'ist', 'sind',
        'auch', 'auf', 'für', 'fur', 'mit', 'sich', 'aber', 'oder', 'wenn', 'weil', 'noch',
        'schon', 'hier', 'dann', 'sehr', 'mehr', 'haben', 'werden', 'kann', 'heute', 'über',
        'zusammen', 'sprechen', 'uns', 'hallo',
    }),
    'it': frozenset({
        'gli', 'delle', 'della', 'dello', 'degli', 'che', 'non', 'per', 'con', 'una', 'sono',
        'come', 'anche', 'questo', 'questa', 'tutto', 'molto', 'quando', 'dove', 'perché',
        'perche', 'fare', 'oggi', 'ciao', 'grazie', 'nostro', 'vostro', 'siamo',
    }),
    'nl': frozenset({
        'het', 'een', 'van', 'dat', 'niet', 'met', 'voor', 'zijn', 'maar', 'ook', 'aan', 'nog',
        'wel', 'naar', 'dan', 'bij', 'uit', 'over', 'deze', 'dit', 'wij', 'jullie', 'vandaag',
    }),
    'id': frozenset({
        'yang', 'dan', 'ini', 'itu', 'dengan', 'untuk', 'tidak', 'dari', 'pada', 'adalah',
        'akan', 'juga', 'bisa', 'kita', 'kami', 'mereka', 'saya', 'kamu', 'hari', 'tentang',
    }),
    'tr': frozenset({
        'bir', 've', 'bu', 'için', 'icin', 'ile', 'ama', 'çok', 'cok', 'daha', 'gibi', 'olarak',
        'var', 'olan', 'değil', 'degil', 'nasıl', 'nasil', 'bugün', 'bugun', 'merhaba',
    }),
    'pl': frozenset({
        'nie', 'jest', 'się', 'sie', 'jak', 'ale', 'czy', 'tak', 'dla', 'przez', 'tego', 'jako',
        'tylko', 'bardzo', 'dzisiaj', 'wszystko', 'cześć', 'czesc',
    }),
    'vi': frozenset({
        'của', 'và', 'là', 'trong', 'cho', 'không', 'một', 'những', 'được', 'với', 'này',
        'khi', 'như', 'các', 'tôi', 'chúng', 'hôm', 'nay',
    }),
}


def _detect_latin_language(joined: str) -> str:
    """Distinguish non-English Latin-script languages from English without false positives."""
    words = [w.lower() for w in re.findall(r"[^\W\d_]+", joined)]
    en_hits = sum(1 for w in words if w in _LATIN_STOPWORDS['en'])
    best_lang = 'en'
    best_score = 0.0
    for lang, vocab in _LATIN_STOPWORDS.items():
        if lang == 'en':
            continue
        word_hits = sum(1 for w in words if w in vocab)
        unique_re = _LATIN_UNIQUE_RE.get(lang)
        unique_hits = len(unique_re.findall(joined)) if unique_re is not None else 0
        # Require either language-unique diacritics + lexical support or strong stopword dominance over English.
        score = word_hits + (unique_hits * 1.5)
        if score > best_score and (
            (unique_hits >= 2 and word_hits >= 1 and score > en_hits * 1.2)
            or (unique_hits >= 1 and word_hits >= 2 and score >= en_hits * 1.5)
            or (word_hits >= 3 and word_hits >= max(2, en_hits * 1.5))
        ):
            best_score = score
            best_lang = lang
    return best_lang
TAG_LIMIT = 10
MAX_TAGS = 5
MAX_SEGMENT_LINES = 12  # translated sentences may span short ASR rows; reject only paragraph-sized lumps

PROMPT = (
    '당신은 숏폼 패키징 편집자입니다. lines(시간순으로 정렬된 원본 자막이며 문장이 중간에 잘린 경우가 많고 각 행에 id가 있음)를 바탕으로 이 인터뷰의 패키징을 만들어 JSON으로 반환하세요:\n'
    '{"title_lines":["...","..."],"accent_line":1,"segments":[{"from":0,"to":2,"text":"..."}],'
    '"speakers":[{"line":0,"name":"...","role":"..."}],"tags":[{"line":0,"text":"..."}],'
    '"highlights":[{"line":0,"word":"..."}]}\n'
    '규칙: title_lines는 audience_language로 1–2행을 쓰고, 각 행은 title_limit자를 넘지 않으며, 가장 시선을 끄는 주장을 요약하되 지어내지 마세요. '
    '두 행을 합치면 완결된 한 문장이거나 완결된 두 구절이어야 하고, 길기보다 짧게 쓰며, 중간에서 끊거나 대시로 반 문장을 잇지 말고, 마크다운이나 HTML 기호는 쓰지 마세요. '
    'accent_line은 강조할 행의 인덱스(0 또는 1)입니다. '
    'segments는 lines를 완결된 문장 단위로 다시 나눕니다. from/to는 연속된 행 id 구간이며, 순서대로 이어지고 모든 행을 덮고 겹치지 않아야 합니다. '
    '각 구간은 1–2문장만 담고 최대 4행까지 덮으며, 긴 내용을 한 구간으로 합치지 마세요. '
    'translate가 true이면 text는 해당 구간을 audience_language로 옮긴 구어체 번역입니다(군말은 빼고 사실을 보태지 않음). '
    'protected_terms는 원본 자막과 중국어 제목에 이미 나온 고유명사나 용어입니다. 제목과 번역에서 이를 언급할 때는 원문 철자를 유지하고, 지명으로 바꾸거나 음역을 추측하지 마세요. '
    'translate가 false이면 자막은 원문을 그대로 쓰고 segments는 빈 배열 []로 반환하며 원문을 되풀이하지 마세요. '
    'speakers에는 lines 또는 known_names에 분명히 나온 인물 이름만 쓰고, role에는 공개된 신분을 쓰며(불확실하면 비움), line은 이 사람이 처음 말한 행입니다. '
    'name은 audience_language로 시청자에게 보여 줄 이름을 씁니다. 중국어 시청자에게는 黄仁勋라고 쓰고 Jensen Huang이라고 쓰지 마세요. '
    '불확실하면 빈 배열을 반환하고 신분을 절대 추측하지 마세요. '
    'tags는 template이 interview_zh일 때만 2–4개의 편집 코멘트로 주며(중국어·한국어는 각 10자 이내, 영어는 30자 이내), 이 문장에서 가장 임팩트 있는 내용을 구체적으로 짚어야 합니다. '
    '글자는 audience_language를 사용합니다(영어 플랫폼에는 중국어를 쓰면 안 됨). 예: "7분 만에 석 달 치 끝내기", "물러서서 앞서기". "논리가 명확함", "핵심을 찌름", "알짜배기" 같은 두루뭉술한 평가는 금지이며, line은 코멘트 대상 행을 가리킵니다. '
    'highlights는 template이 podcast_en일 때만 주며, 3–4행마다 최대 하나이고, word는 그 행(번역 후)에 나오는 단일 키워드여야 합니다. '
    '추가로 "marks"를 반환하세요. 문장마다 하나씩 {"line":행id,"text":"키워드","speaker":"화자"}입니다. '
    '선택 항목 marks[].emoji_topic: 맥락을 보고 장면이 뚜렷하게 떠오를 때만 소수의 핵심 문장에 주제 하나를 고르세요. '
    f'값은 {", ".join(TOPICS)} 중 하나입니다. 알맞은 주제가 없으면 생략하고 이모지 자체는 출력하지 마세요. '
    'line은 그 문장이 덮는 행 중 하나의 id이고, text는 그 문장의 번역문(또는 원문)에서 가장 표시해야 할 짧은 단어나 구절(중국어·한국어는 2–8자, 영어는 한 단어)입니다. '
    '그 문장 text의 연속된 부분 문자열이어야 하며, 문장 전체여서는 안 되고 지어내면 안 됩니다. '
    'speaker는 이 문장을 실제로 말한 사람이며, speakers의 name과 같아야 하고 audience_language 표기를 써야 합니다. '
    '진행자와 게스트를 구분해 표시하고, 유일한 게스트를 모든 문장에 표시하지 마세요. 진행자의 문장은 speaker를 생략하고, 불확실해도 speaker를 생략하세요. '
    '추가로 "deck"을 반환할 수 있습니다. 주제를 요약하는 완결된 영어 이탤릭 리드 한 줄이며 60자 이내입니다. 예: "Jensen Huang on the five-layer cake". '
    '완결된 한 문장을 쓸 수 없으면 생략하고, 잘린 반 문장을 반환하지 마세요. '
    '추가로 "issue"를 반환할 수 있습니다. 잡지 하단의 프로그램과 날짜이며 60자 이내입니다. 예: "DWARKESH PODCAST · 2026.04.15". 불확실하면 생략하세요. '
    '추가로 "mood"를 반환하세요. 이 내용 자체의 정서에 따라 하나를 고릅니다: calm(차분하고 이성적인 분석), serious(진지함, 위험, 경고), '
    'bold(강한 주장, 갈등, 폭발력), warm(진솔함, 감동, 개인 경험), playful(가볍고 유머러스하며 재미있음).'
)

# Content looks: the mood decides which palettes and styles fit; a seed from the content picks
# among them, so different clips look different while one clip looks the same on every platform.
MOOD_LOOKS = {
    'calm': (('azure', 'mint', 'lilac'), {'interview_zh': ('classic', 'spotlight'), 'podcast_en': ('cinematic', 'boxed')}),
    'serious': (('azure', 'amber'), {'interview_zh': ('classic', 'boxed'), 'podcast_en': ('cinematic', 'boxed')}),
    'bold': (('lemon', 'coral'), {'interview_zh': ('boxed', 'classic'), 'podcast_en': ('pop', 'boxed')}),
    'warm': (('amber', 'rose'), {'interview_zh': ('spotlight', 'classic'), 'podcast_en': ('boxed', 'cinematic')}),
    'playful': (('rose', 'lemon', 'mint'), {'interview_zh': ('boxed', 'spotlight'), 'podcast_en': ('pop', 'boxed')}),
}


def choose_look(template: str, mood: object, seed: str, avoid: tuple[str, ...] = ()) -> dict[str, str | None]:
    """{'mood', 'palette', 'style'} for this content; no valid mood keeps the golden default look.

    `avoid` = palettes already used by the other clips of this batch: pick a fresh one when the
    mood allows, so a batch the model calls all "bold" still does not repeat one colour.
    """
    import random
    if mood not in MOOD_LOOKS:
        return {'mood': None, 'palette': None, 'style': None}
    palettes, styles = MOOD_LOOKS[mood]
    pick = random.Random(f'{seed}:{mood}')
    fresh = [p for p in palettes if p not in avoid] or list(palettes)
    return {'mood': mood, 'palette': pick.choice(fresh), 'style': pick.choice(styles[template])}


def _clean(text: str) -> str:
    """Model text as plain words: decode HTML entities, drop markdown emphasis."""
    import html
    return re.sub(r'[*_`#]+', '', html.unescape(text)).strip()


def _seed(lines: list[dict[str, Any]]) -> str:
    return f"{lines[0]['start']:.1f}-{lines[-1]['end']:.1f}" if lines else ''


def source_language(texts: list[str]) -> str:
    joined = ' '.join(str(t) for t in texts if t)
    cjk, latin = len(CJK.findall(joined)), len(LATIN.findall(joined))
    if len(KANA.findall(joined)) >= max(5, cjk * 0.1):
        return 'ja'  # Japanese: kanji alone must not pass for Chinese
    if len(HANGUL.findall(joined)) >= max(6, latin * 0.5):
        return 'ko'
    if cjk >= max(10, latin * 0.5):
        return 'zh'
    cyrillic = len(CYRILLIC.findall(joined))
    if cyrillic >= max(8, latin * 0.5):
        uk = len(UKRAINIAN.findall(joined))
        if uk >= 2 or (uk >= 1 and cyrillic < 25):
            return 'uk'
        return 'ru'
    arabic_script, persian = len(ARABIC_SCRIPT.findall(joined)), len(PERSIAN.findall(joined))
    if arabic_script >= max(8, latin * 0.5) and persian >= 1:
        return 'fa'
    if persian >= 2 and arabic_script >= latin:
        return 'fa'
    if arabic_script >= max(8, latin * 0.5):
        return 'ar'
    if len(DEVANAGARI.findall(joined)) >= max(8, latin * 0.5):
        return 'hi'
    if len(THAI.findall(joined)) >= max(8, latin * 0.5):
        return 'th'
    if latin >= 20 and cjk < latin * 0.05 and arabic_script < latin * 0.05 and cyrillic < latin * 0.05:
        return _detect_latin_language(joined)
    return 'other'


def effective_audience_language(
    strategy_audience: str,
    src: str,
    *,
    burned_language: str | None = None,
    requested_language: str | None = None,
    ui_locale: str | None = None,
) -> str:
    """Resolve the audience language for packaging, post copy, and titles.

    Delegates to the canonical `resolve_output_language()` policy in `languages.py`:
    1. Explicit `requested_language` (not `'source'`) always wins.
    2. Default `'source'` preserves detected `src` across all platforms.
    3. Unknown/no-speech falls back to `ui_locale`, `burned_language`, then `strategy_audience`.
    """
    return resolve_output_language(
        requested_language=requested_language,
        source_language=src,
        ui_locale=ui_locale,
        platform_default_language=strategy_audience,
        burned_language=burned_language,
    )


def draft_lines(entries: list[dict[str, Any]], scenes: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Subtitle rows used by the draft, clipped to its scenes, in source seconds."""
    from backend.pipeline.quality import to_seconds
    lines = []
    for scene in scenes:
        for entry in entries:
            start, end = to_seconds(entry['start_time']), to_seconds(entry['end_time'])
            text = str(entry.get('text') or '').strip()
            if not text or end <= scene['start'] or start >= scene['end']:
                continue
            from backend.services.studio.caption_layout import timed_screens, width
            # Paragraph cues need pages on their source clock, just like landscape subtitles.
            # This also avoids silently losing their tail to PackagingCue's 600-character cap.
            pages = timed_screens(text, start, end, 24) if len(text) > 600 or (end - start > 8 and width(text) > 48) else [(start, end, text, '')]
            source_text = str(entry.get('source_text') or '').strip()
            for a, b, page, _ in pages:
                a, b = max(a, scene['start']), min(b, scene['end'])
                # Silence-snapped cuts can overlap only the last few milliseconds of the
                # previous question. Do not replay that entire row in captions or translation.
                if b - a >= min(.15, (end - start) * .2):
                    row = {'start': a, 'end': b, 'text': page.replace('\\N', ' ')}
                    if source_text:
                        row['source_text'] = source_text[:900]
                    lines.append(row)
    return lines


def _fallback_title(draft: dict[str, Any], language: str) -> list[str]:
    import textwrap
    hook = _clean(draft.get('hook') or '')
    title = _clean(draft.get('title') or '')
    if language == 'zh' and hook and not CJK.search(hook) and title and CJK.search(title):
        text = title
    else:
        text = hook or title
    # Width follows the title's own language: an English title on a Chinese platform is not cut at 12.
    detected = source_language([text])
    own = detected if detected in TITLE_LIMIT else 'en'
    from backend.services.studio.caption_layout import lines_for
    title_lim = TITLE_LIMIT.get(own, 36)
    wrap = lambda t: lines_for(t, title_lim) if wrap_mode_for(own) == 'cjk_char' else textwrap.wrap(t, width=title_lim, break_long_words=True)  # noqa: E731
    # Keep whole clauses: two lines of the first clauses read better than a line cut mid-phrase.
    clauses = [c for c in re.split(r'(?<=[，。：；！？、,:;!?—،؛؟])', text) if c.strip()]
    kept = ''
    for clause in clauses:
        if len(wrap(kept + clause)) > 2:
            break
        kept += clause
    kept = kept.rstrip('，、：；,:;—،؛ ') or text
    return wrap(kept)[:2] if text else []


def _names_allowed(name: str, haystack: str) -> bool:
    parts = [p for p in re.split(r'\s+', name.strip()) if p]
    return bool(parts) and all(p.lower() in haystack for p in parts[:1])


_EN_STOP = {
    'the', 'a', 'an', 'and', 'or', 'to', 'of', 'in', 'on', 'for', 'that', 'this', 'with', 'is', 'are',
    'was', 'were', 'be', 'it', 'as', 'at', 'by', 'from', 'i', 'you', 'he', 'she', 'we', 'they',
}


def _accept_phrase(phrase: str, text: str) -> str:
    """The phrase only counts when it is a short piece of the cue, not the whole sentence."""
    phrase = _clean(phrase)
    if not phrase or not text or phrase == text or len(phrase) > 30:
        return ''
    if phrase in text:
        return phrase
    at = text.lower().find(phrase.lower())
    if at < 0:
        return ''
    return text[at:at + len(phrase)]


_HOST_NAMES = {'主持人', '嘉宾', '采访者', '记者', 'host', 'interviewer', 'guest'}


def key_phrase(text: str, original: str = '') -> str:
    """One highlight already inside `text`. The same inputs always return the same phrase.

    A figure the speaker said wins. Otherwise the last whole word of the last clause
    (a 的/了/着 split, not a 4-character slice), or the last content word of an English line.
    `original` is unused on purpose: a Chinese phrase is not mapped onto an English translation.
    """
    del original
    cleaned = ' '.join(str(text or '').split())
    if not cleaned:
        return ''
    number = re.search(
        r'\d+(?:\.\d+)?(?:\s*[十百千万亿])?(?:\s*(?:倍|个|%|％|年|天|小时|分钟|秒|元|块))?',
        cleaned,
    )
    if number:
        token = number.group().strip()
        if token and token != cleaned and token in cleaned:
            return token[:30]
    parts = [part.strip() for part in re.split(r'[，。！？、；,.!?;:]+', cleaned) if part.strip()]
    chunk = parts[-1] if parts else cleaned
    if CJK.search(chunk):
        from backend.services.studio.cjk_segment import whole_phrase
        phrase = whole_phrase(chunk) or whole_phrase(cleaned)
        if phrase and phrase != cleaned and phrase in cleaned and not phrase.startswith(tuple('的了着过')):
            return phrase[:8]
        return ''
    words = re.findall(r"[^\W\d_](?:[^\W\d_']|'(?=[^\W\d_]))*", cleaned)
    content = [word for word in words if word.lower() not in _EN_STOP and len(word) > 3]
    chosen = content[-1] if content else (words[-1] if words else '')
    if chosen and chosen != cleaned:
        return chosen[:30]
    return ''


def _cjk_guest_names(*blobs: str) -> list[str]:
    found: list[str] = []
    for blob in blobs:
        for token in re.split(r'[\s,，、/|]+', blob or ''):
            token = token.strip()
            if len(token) < 2 or token.lower() in _HOST_NAMES or not CJK.search(token) or LATIN.search(token):
                continue
            if token not in found:
                found.append(token)
    return found


def _localize_zh_name(name: str, audience: str, *blobs: str) -> str:
    """The Chinese form of a Latin name, or '' when this listing has no single CJK guest.

    黄仁勋 stays. Jensen Huang becomes 黄仁勋 when that Chinese name is the only guest in the
    known names or the roster. An unmapped Latin name is left for the caller: the cover title
    is no longer burned in its place.
    """
    name = (name or '').strip()
    if not name:
        return ''
    if audience != 'zh' or CJK.search(name) or not LATIN.search(name):
        return name
    guests = _cjk_guest_names(*blobs)
    if len(guests) != 1:
        return ''
    folded = ' '.join(blobs).lower()
    tokens = [part.lower() for part in re.split(r'\s+', name) if len(part) > 1]
    if any(token in folded for token in tokens):
        return guests[0]
    nonempty = [blob.strip() for blob in blobs if str(blob or '').strip()]
    if len(nonempty) == 1 and nonempty[0] == guests[0]:
        return guests[0]
    return ''


_NOT_A_NAME = {
    'the', 'a', 'an', 'how', 'why', 'what', 'when', 'where', 'who',
    'interview', 'podcast', 'episode', 'official', 'full', 'on', 'and', 'with',
}


def _exact_person(text: str) -> str:
    """A name and nothing else: 黄仁勋, or Sam Altman, or Mary J. Smith."""
    text = ' '.join(str(text or '').split())
    if not text or text.lower() in _HOST_NAMES:
        return ''
    if CJK.search(text) and not LATIN.search(text):
        return text if re.fullmatch(r'[㐀-鿿]{2,4}', text) and text not in _HOST_NAMES else ''
    words = text.split()
    if not 2 <= len(words) <= 3:
        return ''
    if not all(re.fullmatch(r"[A-Z][A-Za-z'.-]{1,30}", word) for word in words):
        return ''
    if any(word.lower() in _HOST_NAMES or word.lower() in _NOT_A_NAME for word in words):
        return ''
    if len(words) == 3 and not re.fullmatch(r"[A-Z]\.?", words[1]):
        return ''
    return ' '.join(words)


def _listing_guest(known_names: str) -> str:
    """The one person a public title names. Empty when the title does not name one person.

    ``Sam Altman on Astra, AGI...`` and ``Sam Altman: Never a Better Time`` and ``黄仁勋：五层蛋糕``
    name the guest. A channel pasted after that title is not a second guess.
    """
    text = ' '.join(str(known_names or '').split())
    if not text:
        return ''
    titled = re.split(r'[:：|｜]', text, maxsplit=1)[0].strip()
    named = re.match(r'^(.+?)\s+on\s+\S', titled, flags=re.IGNORECASE)
    return _exact_person(named.group(1) if named else titled)


def _apply_audience_names(speakers: list[dict], cues: list[dict], audience: str, known_names: str) -> tuple[list[dict], list[dict]]:
    """Rewrite a Latin guest to the one Chinese name we actually know. Leave every other name as written.

    Sam Altman stays Sam Altman when the package has no 黄仁勋 to put in his place. Street
    paints that Latin name: the cover title is not burned underneath it.
    """
    if audience != 'zh':
        return speakers, cues
    renamed = []
    for item in speakers:
        original = str(item.get('name') or '')
        name = _localize_zh_name(original, audience, known_names)
        renamed.append({**item, 'name': name or original})
    roster = ' '.join(item['name'] for item in renamed)
    for cue in cues:
        if not isinstance(cue, dict):
            continue
        original = str(cue.get('speaker') or '')
        localized = _localize_zh_name(original, audience, known_names, roster)
        cue['speaker'] = localized or original
    return renamed, cues


def _speaker_name(text: str, start: float, claimed: str, speakers: list[dict]) -> str:
    """Who is talking in this cue. Only a name the cue claimed, or the one name the line itself says.

    The person who is on screen at `start` is not assumed to be the speaker. One guest in the
    roster used to label the host's lines as well.
    """
    del start
    known = [item for item in speakers if str(item.get('name') or '').strip()]
    names = {item['name'] for item in known}
    if claimed and claimed in names:
        return claimed
    mentioned = [item['name'] for item in known if item['name'] and item['name'] in (text or '')]
    if len(mentioned) == 1:
        return mentioned[0]
    return ''


def _stamp_cues(payload: dict) -> dict:
    """Fill a missing emphasis and speaker, then validate. Classic ASS never reads these fields."""
    speakers = list(payload.get('speakers') or [])
    deck = _clean(str(payload.get('deck') or '')) if payload.get('deck') else ''
    payload = {**payload, 'deck': deck if deck and LATIN.search(deck) and len(deck) <= 80 else ''}
    cues = []
    for cue in payload.get('cues') or []:
        if not isinstance(cue, dict):
            continue
        text = str(cue.get('text') or '')
        phrase = _accept_phrase(str(cue.get('emphasis') or ''), text) or key_phrase(text, str(cue.get('original') or ''))
        speaker = _speaker_name(text, cue.get('start') or 0, str(cue.get('speaker') or '').strip(), speakers)
        cues.append({**cue, 'emphasis': phrase, 'speaker': speaker})
    payload = {**payload, 'cues': cues}
    return Packaging.model_validate(payload).model_dump()


def build_packaging(draft: dict[str, Any], lines: list[dict[str, Any]], strategy, *, burned: bool = False,
                    burned_language: str | None = None, known_names: str = '', call: Callable[[str, dict], dict] | None = None,
                    avoid_palettes: tuple[str, ...] = (), allow_model: bool = True) -> dict[str, Any]:
    """Packaging dict for `Draft.packaging`; never raises for model problems."""
    template = strategy.template
    src = source_language([line['text'] for line in lines])
    audience = effective_audience_language(
        strategy.audience_language,
        src,
        burned_language=burned_language,
        requested_language=draft.get('language'),
    )
    # Captions already in the picture replace ours only when the audience reads them: Chinese
    # captions on a Chinese talk need nothing more for Douyin but English ones for TikTok; English
    # captions on a Japanese talk (read from the frame, else assumed to follow the speech) are
    # enough for TikTok, while Douyin still needs Chinese.
    captions = not burned or (burned_language or src) != audience
    translate = captions and src != audience
    base = {'template': template, 'audience_language': audience, 'source_language': src, 'burned_captions': burned}
    # Foreign titles on English platforms stay hidden; a rejected translation later preserves
    # readable source captions rather than silently removing the subtitle track.
    fallback_title = [line for line in _fallback_title(draft, audience) if not foreign_for(audience, line)]
    fallback = {**base, 'title_lines': fallback_title, 'fallback': True,
                'cues': [] if not captions or translate else [
                    {
                        'start': l['start'], 'end': l['end'], 'text': l['text'][:600], 'original': '',
                        **({'source_text': l['source_text'][:900]} if l.get('source_text') else {}),
                    }
                    for l in lines
                ]}
    if translate and not burned:
        fallback['cues'] = source_cues(lines, audience)
        if fallback['cues']:
            fallback['fallback_captions'] = 'source'
    if not lines or not allow_model:
        return _stamp_cues(fallback)
    if call is None:
        from backend.services.studio.intelligence import text_json as call
    payload = {'template': template, 'audience_language': audience, 'translate': translate,
               'title_limit': TITLE_LIMIT.get(audience, 36), 'title_hint': draft.get('title', ''),
               'line_count': len(lines), 'last_line_id': len(lines) - 1,
               'protected_terms': _protected_terms(draft, lines, audience),
               'known_names': known_names[:300], 'lines': [{'id': i, 'text': l['text']} for i, l in enumerate(lines)]}
    # Short ASR rows make the segment contract easy to break once; a second try with the reason
    # usually fixes it, and losing the whole package (captions included) costs far more.
    reserve = 0
    if translate and clip_job_active():
        reserve = min(TRANSLATION_RESERVE_SEC, clip_job_read_timeout(PACKAGING_BUDGET_SEC) / 5)
    structured_window = clip_job_read_timeout(PACKAGING_BUDGET_SEC) - reserve if clip_job_active() else 0
    first_limit = min(FIRST_STRUCTURED_LIMIT_SEC, structured_window / 2) if structured_window >= 60 else None
    retry_buffered = False
    can_translate = True
    for attempt in range(2):
        try:
            started = time.monotonic()
            attempt_limit = first_limit if attempt == 0 else None
            deadline = clip_step_budget(attempt_limit or PACKAGING_BUDGET_SEC, reserve_seconds=reserve) if attempt_limit or reserve else nullcontext()
            with deadline:
                try:
                    checkpoint()
                    with buffered_completion() if retry_buffered else nullcontext():
                        result = call(PROMPT, payload)
                    checkpoint()
                except JobDurationExceeded:
                    logger.warning('Packaging deadline phase=structured attempt=%d rows=%d elapsed_ms=%d',
                                   attempt + 1, len(lines), round((time.monotonic() - started) * 1000))
                    if not (attempt_limit or reserve) or not budget_expired():
                        raise
                    if attempt_limit:
                        retry_buffered = True
                        continue
                    break
            return _stamp_cues(_validated(result, lines, base, translate, burned, known_names, draft, avoid_palettes, captions))
        except (JobDurationExceeded, JobStopped, ProjectDeleted, ServiceRestarted):
            raise
        except (ValueError, TypeError) as error:
            logger.warning('Packaging response rejected phase=structured attempt=%d type=%s', attempt + 1, type(error).__name__)
            payload = {**payload, 'previous_error': f'지난 응답이 기준에 맞지 않았습니다: {error}. 규칙을 엄격히 지켜 다시 반환하세요.'}
        except Exception as error:  # noqa: BLE001 - packaging must never block output
            logger.warning('Packaging fell back: %s', type(error).__name__)
            can_translate = False
            break
    if translate and can_translate:
        # Both the translation and the structured attempt spend the original batch budget.
        checkpoint()
        keep_orig = (template == 'interview_zh' or draft.get('subtitle_mode') == 'bilingual') and not burned
        translated = _translated_rows(lines, audience, call, keep_original=keep_orig,
                                      protected_terms=_protected_terms(draft, lines, audience))
        if translated:
            fallback.update(cues=translated, fallback_captions='translated')
    return _stamp_cues(fallback)


def source_cues(lines: list[dict[str, Any]], audience: str) -> list[dict[str, Any]]:
    return [
        {
            'start': l['start'], 'end': l['end'], 'text': l['text'][:600], 'original': '',
            **({'source_text': l['source_text'][:900]} if l.get('source_text') else {}),
        }
        for l in lines if not foreign_for(audience, l['text'])
    ]


def _translated_rows(lines: list[dict[str, Any]], audience: str, call, *, keep_original=False,
                     protected_terms: list[str] | None = None) -> list[dict[str, Any]]:
    language = LANGUAGE_NAMES.get(audience, audience)
    started = time.monotonic()
    try:
        result = call(f'lines를 한 줄씩 {language}(으)로 번역하세요. 구어체로 자연스럽게, 합치거나 빠뜨리지 말고 사실을 보태지 마세요. '
                      'protected_terms의 원문 고유명사와 용어는 번역문에서 철자를 유지하고, 음역을 추측하거나 지명으로 바꾸지 마세요. '
                      '입력 id마다 정확히 한 번씩 반환하세요. {"lines":[{"id":0,"text":"..."}]} 형식으로 반환하세요.',
                      {'protected_terms': protected_terms or [],
                       'lines': [{'id': i, 'text': line['text']} for i, line in enumerate(lines)]})
        checkpoint()
        rows = (result or {}).get('lines') if isinstance(result, dict) else None
        if not isinstance(rows, list) or len(rows) != len(lines):
            return []
        if all(isinstance(r, dict) for r in rows):
            ids = [r.get('id') for r in rows]
            if any(type(i) is not int for i in ids) or set(ids) != set(range(len(lines))):
                return []
            rows = [r.get('text') for r in sorted(rows, key=lambda r: r['id'])]
        # Accept the earlier ordered-string contract too; never silently zip a short result.
        if not all(isinstance(r, str) and _clean(r) and not foreign_for(audience, r) for r in rows):
            return []
        if audience == 'zh' and not any(CJK.search(r) for r in rows):
            return []
        for line, row in zip(lines, rows):
            _check_preserved_terms(line['text'], _clean(row)[:600], protected_terms or [])
        return [
            {
                'start': l['start'],
                'end': l['end'],
                'text': _clean(r)[:600],
                'original': l['text'][:900] if keep_original else '',
                **({'source_text': l['text'][:900]} if keep_original else {}),
            }
            for l, r in zip(lines, rows)
        ]
    except JobDurationExceeded:
        logger.warning('Packaging deadline phase=translation rows=%d elapsed_ms=%d',
                       len(lines), round((time.monotonic() - started) * 1000))
        raise
    except (JobStopped, ProjectDeleted, ServiceRestarted):
        raise
    except Exception as error:  # noqa: BLE001
        logger.warning('Row translation failed: %s', type(error).__name__)
        return []


def _line(result_item: dict, lines: list) -> int | None:
    index = result_item.get('line') if isinstance(result_item, dict) else None
    return index if isinstance(index, int) and 0 <= index < len(lines) else None


_CLAUSE_END = re.compile(r'(?<=[。！？；，、…!?;,])')


def _jumps(lines, start, end):
    """Line ids inside a segment where the next line is not the one spoken next.

    Draft lines follow the edit, so a cold open puts later speech first. A segment that groups
    the cold open with the shot after it runs backwards (1245.78 -> 1236.22) or skips the cold
    open's lines in the source. A plain cut between consecutive lines is not a jump.
    """
    jumps = []
    for i in range(start, end):
        here, there = lines[i], lines[i + 1]
        backwards = there['start'] < here['end'] - .05
        skipped = any(here['end'] - .05 <= line['start'] < there['start'] - .05
                      for k, line in enumerate(lines) if not start <= k <= end)
        if backwards or skipped:
            jumps.append(i)
    return jumps


def _split_at_jumps(lines, start, end, text):
    """Split a segment's text where its lines jump, at the clause nearest each run's share of the text.

    Each run keeps its own subtitle timing. A jump with no clause break near it stays joined to
    the run before; a run that still goes backwards is timed on its first run's lines only.
    """
    jumps = _jumps(lines, start, end)
    if not jumps:
        return [((start, end), text)]
    clauses = [c for c in _CLAUSE_END.split(text) if c]
    sizes = [max(1, len(line['text'])) for line in lines[start:end + 1]]
    total, chars = sum(sizes), len(text)
    cuts, used = [], 0
    edges = [sum(len(c) for c in clauses[:k]) for k in range(1, len(clauses))]
    for jump in jumps:
        target = sum(sizes[:jump - start + 1]) / total * chars
        choices = [k for k, edge in enumerate(edges) if k >= used]
        if not choices:
            continue
        best = min(choices, key=lambda k: abs(edges[k] - target))
        if abs(edges[best] - target) > max(4, chars * .25):
            continue
        cuts.append((jump, best + 1))
        used = best + 1
    runs, lo, at = [], start, 0
    for jump, clause in cuts:
        runs.append(((lo, jump), ''.join(clauses[at:clause])))
        lo, at = jump + 1, clause
    runs.append(((lo, end), ''.join(clauses[at:])))
    out = []
    for (a, b), piece in runs:
        inner = [j for j in jumps if a <= j < b and lines[j + 1]['start'] < lines[j]['end'] - .05]
        if inner:
            b = inner[0]  # still backwards: keep the text on the lines it starts with
        out.append(((a, b), piece))
    return out


def _segments(raw, lines, translate):
    """Sentence cues from model segments: contiguous, ordered, covering every line exactly once.

    Source subtitles are often cut mid-sentence, so the model regroups lines into sentences; each
    cue spans its lines' times and keeps their joined original text for bilingual captions.
    """
    if not isinstance(raw, list) or not raw:
        raise ValueError('segments missing')
    cues, expected = [], 0
    for item in raw:
        item = item if isinstance(item, dict) else {}
        start, end = item.get('from'), item.get('to')
        text = _clean(str(item.get('text') or ''))
        if not (isinstance(start, int) and isinstance(end, int)) or start != expected or end < start or end >= len(lines):
            raise ValueError('segments are not contiguous')
        if end - start >= MAX_SEGMENT_LINES:
            raise ValueError('segment spans too many lines')
        if not text or len(text) > 600:
            raise ValueError('segment text invalid')
        for (lo, hi), piece in _split_at_jumps(lines, start, end, text):
            original = ' '.join(line['text'] for line in lines[lo:hi + 1])
            cue_row = {
                'start': lines[lo]['start'], 'end': lines[hi]['end'], 'text': piece,
                'original': original[:900] if translate else '', 'lines': (lo, hi), 'group': (start, end),
            }
            if translate and original:
                cue_row['source_text'] = original[:900]
            cues.append(cue_row)
        expected = end + 1
    if expected != len(lines):
        raise ValueError(f'segments do not cover every line: expected ids 0..{len(lines) - 1}, stopped at {expected - 1}')
    return cues


def _validated(result, lines, base, translate, burned, known_names, draft, avoid_palettes=(), captions=None):
    if not isinstance(result, dict):
        raise TypeError('packaging response is not an object')
    audience = base['audience_language']
    raw_titles = result.get('title_lines')
    raw_titles = [raw_titles] if isinstance(raw_titles, str) else raw_titles if isinstance(raw_titles, list) else []
    titles = [_clean(t) for t in raw_titles if isinstance(t, str) and _clean(t)][:2]
    if audience == 'zh' and any(KANA.search(t) for t in titles):
        titles = []  # a Japanese title on a Chinese platform: use the draft title instead
    if audience == 'zh' and titles and not any(CJK.search(t) for t in titles) and CJK.search(str(draft.get('title') or '')):
        titles = []  # English title drift on a Chinese audience target: fall back to the Chinese draft title
    if any(foreign_for(audience, t) for t in titles):
        titles = []  # a Chinese title on an English platform: never shown; the fallback below is filtered too
    protected = _protected_terms(draft, lines, audience)
    if protected and any(not _term_present(term, ' '.join(titles)) for term in protected):
        titles = []  # The existing mixed title is safer than renaming its people/terms.
    limit = TITLE_LIMIT.get(audience, 36)
    if titles and any(len(t) > limit + 2 for t in titles):
        # Models often return one long line: keep their wording when it fits two lines, breaking
        # Chinese at punctuation / natural joints and Latin at spaces, never through a word.
        from backend.services.studio.caption_layout import lines_for
        joined = ('' if wrap_mode_for(audience) in ('cjk_char', 'thai_cluster') else ' ').join(titles)
        cap = 16 if audience in ('zh', 'zh-Hant') else (20 if audience == 'ja' else 40)
        chars = min(cap, max(limit, len(joined) / 2 + 4))  # balanced two lines with slack for word boundaries
        # lines_for works in display width (CJK 1, Latin 0.55); convert the character budget.
        rewrapped = lines_for(joined, chars if wrap_mode_for(audience) == 'cjk_char' else chars * 0.55)
        titles = rewrapped if 0 < len(rewrapped) <= 2 and all(len(t) <= cap for t in rewrapped) else []
    if not titles:
        titles = [line for line in _fallback_title(draft, audience) if not foreign_for(audience, line)]
    accent = result.get('accent_line') if result.get('accent_line') in (0, 1) else len(titles) - 1
    cues = []
    if captions if captions is not None else (not burned or translate):
        if translate:
            cues = _segments(result.get('segments'), lines, translate)  # invalid translation: whole package falls back
            if audience == 'zh' and not any(CJK.search(cue['text']) for cue in cues):
                raise ValueError('Chinese translation contains no Chinese captions')
            groups = {}
            for cue in cues:
                groups.setdefault(cue.pop('group'), []).append(cue['text'])
            for (start, end), texts in groups.items():
                original = ' '.join(line['text'] for line in lines[start:end + 1])
                _check_preserved_terms(original, ''.join(texts), protected)
            if any(foreign_for(audience, cue['text']) for cue in cues):
                raise ValueError('English captions contain Chinese or Japanese text')
        else:
            # Same language: the source rows are what is actually said and carry the tightest timing.
            # Merged sentence segments spread word timing over 20 s+ and drift from the audio.
            cues = [
                {
                    'start': l['start'], 'end': l['end'], 'text': l['text'][:600], 'original': '', 'lines': (i, i),
                    **({'source_text': l['source_text'][:900]} if l.get('source_text') else {}),
                }
                for i, l in enumerate(lines)
            ]
        bilingual_requested = draft.get('subtitle_mode') == 'bilingual'
        if burned or (audience != 'zh' and not bilingual_requested):
            for cue in cues:
                # Burned: the picture already carries a caption, never stack a third line.
                # Non-Chinese single-mode audiences: templates show single-language captions only.
                cue['original'] = ''
                cue.pop('source_text', None)
    haystack = (' '.join(line['text'] for line in lines) + ' ' + known_names + ' ' + draft.get('title', '')).lower()
    speakers, seen = [], set()
    for item in _items(result.get('speakers')):
        index, name = _line(item, lines), str(item.get('name') or '').strip()
        if index is None or not name or len(name) > 40 or name.lower() in seen or not _names_allowed(name, haystack):
            continue
        if foreign_for(audience, name):
            continue  # a nameplate the audience cannot read is worse than none
        role = str(item.get('role') or '').strip()[:60]
        seen.add(name.lower())
        speakers.append({'at': lines[index]['start'], 'name': name, 'role': '' if foreign_for(audience, role) else role})
    if not speakers:
        # The model often leaves speakers empty even when the public title names the guest.
        # Street's nameplate is that name. It is not the cover title, and it is not a guess.
        guest = _listing_guest(known_names)
        if guest and guest.lower() not in seen and _names_allowed(guest, haystack) and not foreign_for(audience, guest):
            speakers.append({'at': lines[0]['start'], 'name': guest, 'role': ''})
    tags = []
    if base['template'] == 'interview_zh':
        for item in _items(result.get('tags'))[:MAX_TAGS]:
            index, text = _line(item, lines), str(item.get('text') or '').strip()
            if index is not None and 0 < len(text) <= (TAG_LIMIT if audience == 'zh' else 30) and not foreign_for(audience, text):
                tags.append({'at': lines[index]['start'] + .2, 'text': text})
    highlights = []
    if base['template'] == 'podcast_en':
        for item in _items(result.get('highlights')):
            index, word = _line(item, lines), str(item.get('word') or '').strip()
            cue = next((c for c in cues if index is not None and c['lines'][0] <= index <= c['lines'][1]), None)
            if cue and word and len(word) <= 30 and word.lower() in cue['text'].lower():
                highlights.append({'at': cue['start'], 'text': word})
    marks = _items(result.get('marks'))
    kept = speakers[:8]
    for cue in cues:
        lo, hi = cue.get('lines', (0, 0))
        mark = next((item for item in marks if isinstance(item.get('line'), int) and lo <= item['line'] <= hi), {})
        cue['emphasis'] = _accept_phrase(str(mark.get('text') or ''), cue['text'])
        topic = mark.get('emoji_topic')
        if isinstance(topic, str) and topic in TOPICS:
            cue['emoji_topic'] = topic
        cue['speaker'] = str(mark.get('speaker') or '').strip()
        cue.pop('lines', None)
    deck = _clean(str(result.get('deck') or '')) if isinstance(result.get('deck'), str) else ''
    issue = _clean(str(result.get('issue') or ''))[:80] if isinstance(result.get('issue'), str) else ''
    look = choose_look(base['template'], result.get('mood'), _seed(lines), avoid_palettes)
    kept, cues = _apply_audience_names(kept, cues, audience, known_names)
    return {**base, **look, 'title_lines': titles, 'title_accent_line': min(accent, max(0, len(titles) - 1)),
            'cues': cues, 'speakers': kept, 'tags': tags, 'highlights': highlights[:40], 'deck': deck, 'issue': issue}
