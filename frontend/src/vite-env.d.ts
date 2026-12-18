/// <reference types="vite/client" />

interface ImportMetaEnv {
  /** PostHog project API key(공개 key, 프런트에 번들 가능). 설정하지 않으면 이벤트 추적 비활성화. */
  readonly VITE_PUBLIC_POSTHOG_KEY?: string
  /** PostHog 인스턴스 주소, US: https://us.i.posthog.com, EU: https://eu.i.posthog.com */
  readonly VITE_PUBLIC_POSTHOG_HOST?: string
  /** Sentry DSN(공개 클라이언트 DSN). 설정하지 않으면 크래시 보고는 no-op. */
  readonly VITE_PUBLIC_SENTRY_DSN?: string
  /** 빌드 시 주입되는 앱 버전, Sentry release용. */
  readonly VITE_APP_VERSION?: string
  /** Dev-only flag overrides, `name=value` comma separated. Ignored in production builds. */
  readonly VITE_FLAGS?: string
}

interface ImportMeta {
  readonly env: ImportMetaEnv
}

declare module '*.jpg' {
  const content: string
  export default content
}

declare module '*.jpeg' {
  const content: string
  export default content
}

declare module '*.png' {
  const content: string
  export default content
}

declare module '*.svg' {
  const content: string
  export default content
}

declare module '*.webm?url' {
  const src: string
  export default src
}

declare module '*.mp4?url' {
  const src: string
  export default src
}

declare module '*.svg?react' {
  import React from 'react'
  const ReactComponent: React.FunctionComponent<React.SVGProps<SVGSVGElement>>
  export default ReactComponent
}