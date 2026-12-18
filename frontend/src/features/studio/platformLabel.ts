import { t } from '../../i18n'

/** Localized display name for a platform strategy id; the single source for Studio UI labels. */
export function platformLabel(id: string): string {
  switch (id) {
    case 'douyin': return t('Douyin')
    case 'xiaohongshu': return t('Xiaohongshu')
    case 'wechat_channels': return t('위챗 채널')
    case 'kuaishou': return t('콰이쇼우')
    case 'bilibili':
    case 'bilibili_landscape': return t('Bilibili')
    case 'tiktok': return 'TikTok'
    case 'instagram':
    case 'instagram_reels': return 'Instagram Reels'
    case 'youtube':
    case 'youtube_shorts': return 'YouTube Shorts'
    case 'youtube_long': return t('YouTube 영상')
    case 'x':
    case 'twitter': return 'X'
    case 'linkedin': return 'LinkedIn'
    case 'threads': return 'Threads'
    case 'bluesky': return 'Bluesky'
    case 'original': return t('原画')
    default: return t('선택한 플랫폼')
  }
}
