/**
  * 브라우저 「이 페이지 번역」(Chrome / Edge / Safari)은 텍스트 노드를 <font>로 감싼 번역문으로 바꿈.
  * 이후 React가 이 노드들에 removeChild / insertBefore를 하면 노드가 이미 기록된 부모 아래에 없어서,
  * 브라우저가 NotFoundError를 던지고 트리 전체가 ErrorBoundary에 의해 언마운트됨(issue #100: Docker Web 모드에서
  * 해외 사용자가 번역을 켠 채 LLM 제공자를 바꾸면 바로 크래시).
 *
  * 여기서는 이 두 DOM 동작을 「노드가 외부 스크립트에 의해 이동됨 → 건너뜀 / 끝에 추가」로 낮춤.
  * 대가로 번역문에 옛 문구가 남을 수 있지만 페이지 전체가 무너지지는 않음. 방식은 facebook/react#11538의 공식 권장과 같음.
 */

const GUARD_FLAG = '__autoclipDomTranslationGuard'

export function isPageTranslated(): boolean {
  if (typeof document === 'undefined') return false
  const html = document.documentElement
  return (
    html.classList.contains('translated-ltr') ||
    html.classList.contains('translated-rtl') ||
    // Safari / 일부 Chrome 버전은 class를 붙이지 않아, 번역이 주입한 <font> 구조로만 판단할 수 있음
    !!document.querySelector('font[style*="vertical-align: inherit"] > font')
  )
}

export function isDomDisplacementError(error: unknown): boolean {
  const message = error instanceof Error ? error.message : String(error ?? '')
  return (
    /removeChild|insertBefore/.test(message) &&
    /not a child of this node|NotFoundError/i.test(message)
  )
}

export function installDomTranslationGuard(): void {
  if (typeof Node === 'undefined') return
  const proto = Node.prototype as Node & Record<string, unknown>
  if (proto[GUARD_FLAG]) return
  proto[GUARD_FLAG] = true

  const originalRemoveChild = Node.prototype.removeChild
  Node.prototype.removeChild = function removeChild<T extends Node>(this: Node, child: T): T {
    if (child.parentNode !== this) {
      if (import.meta.env.DEV) {
        console.warn('[dom-guard] removeChild 건너뜀: 페이지 번역 같은 외부 스크립트가 노드를 옮김', child)
      }
      return child
    }
    return originalRemoveChild.call(this, child) as T
  }

  const originalInsertBefore = Node.prototype.insertBefore
  Node.prototype.insertBefore = function insertBefore<T extends Node>(
    this: Node,
    newNode: T,
    referenceNode: Node | null,
  ): T {
    if (referenceNode && referenceNode.parentNode !== this) {
      if (import.meta.env.DEV) {
        console.warn('[dom-guard] insertBefore 기준 노드가 옮겨져 끝에 덧붙임', referenceNode)
      }
      return originalInsertBefore.call(this, newNode, null) as T
    }
    return originalInsertBefore.call(this, newNode, referenceNode) as T
  }
}
