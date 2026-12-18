import type { Draft } from './types'
import comicThumbnail from '../../assets/title-presets/comic.webp'
import neonThumbnail from '../../assets/title-presets/neon.webp'
import arenaThumbnail from '../../assets/title-presets/arena.webp'
import pixelThumbnail from '../../assets/title-presets/pixel.webp'
import editorialThumbnail from '../../assets/title-presets/editorial.webp'
import frostedThumbnail from '../../assets/title-presets/frosted.webp'

export const titlePresets = [
  {value:'comic',label:'코믹 임팩트'}, {value:'neon',label:'네온 챌린지'},
  {value:'arena',label:'아레나 슬랜트'}, {value:'pixel',label:'픽셀 아케이드'},
  {value:'editorial',label:'미니멀 볼드'}, {value:'frosted',label:'반투명 자막 카드'},
  {value:'impact',label:'강렬한 큰 글자'}, {value:'card',label:'심플 제목 카드'},
  {value:'plain',label:'기본 텍스트'},
] as const

export function isArtworkStyle(style: Draft['title_style']) {
  return ['comic','neon','arena','editorial','pixel','frosted'].includes(style || '')
}

export function titleVersions(style: Draft['title_style']) {
  const labels = {1:'原版',2:'강화 버전',3:'광택 버전',4:'디자인 보정 버전',5:'임팩트 강화 버전',6:'초기 출시 버전'} as const
  const versions: (keyof typeof labels)[] = style==='comic' ? [6,5,4,3,2,1]
    : style==='pixel'||style==='frosted' ? [6,3]
    : style==='editorial' ? [6,3,2] : [6,3,2,1]
  return versions.map(value=>({value,label:labels[value]}))
}

// Design references help users identify the look; TitleArtwork renders their actual text.
export const titleDesignThumbnails: Partial<Record<NonNullable<Draft['title_style']>, string>> = {
  comic: comicThumbnail,
  neon: neonThumbnail,
  arena: arenaThumbnail,
  pixel: pixelThumbnail,
  editorial: editorialThumbnail,
  frosted: frostedThumbnail,
}
