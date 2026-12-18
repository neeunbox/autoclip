import { isDesktopMode } from '../utils/desktopMode'
import {
  rememberSuccessfulCheck,
  shouldCheckAutomatically,
  shouldRemind,
  type ProgressSnap,
} from './updateSchedule'

export type DownloadEvent = {
  event: 'Started' | 'Progress' | 'Finished'
  data?: { contentLength?: number; chunkLength?: number }
}

export type AppUpdate = {
  version: string
  body?: string | null
  date?: string | Date | null
  download: (onEvent?: (progress: DownloadEvent) => void) => Promise<void>
  installAndRelaunch: () => Promise<void>
  close: () => Promise<void>
}

async function loadUpdater() {
  const { check } = await import('@tauri-apps/plugin-updater')
  return check
}

export async function getAppVersion(): Promise<string> {
  if (!(await isDesktopMode())) return import.meta.env.VITE_APP_VERSION || ''
  try {
    const { getVersion } = await import('@tauri-apps/api/app')
    return await getVersion()
  } catch {
    return import.meta.env.VITE_APP_VERSION || ''
  }
}

export async function checkForUpdate(): Promise<AppUpdate | null> {
  if (!(await isDesktopMode())) return null
  const check = await loadUpdater()
  const update = await check()
  if (!update) return null
  return {
    version: update.version,
    body: update.body,
    date: update.date,
    download: (onEvent) => update.download(onEvent),
    installAndRelaunch: async () => {
      // 먼저 백엔드를 멈춘다. 그러지 않으면 python.exe가 resources\python\*.pyd 를 붙잡고 있어 Windows 덮어쓰기 설치가 실패한다(#224).
      // 멈추지 못해도 계속 진행한다. 설치 프로그램의 PREINSTALL 훅이 설치 폴더 기준으로 한 번 더 정리한다.
      const { invoke } = await import('@tauri-apps/api/core')
      try {
        await invoke('stop_backend_service', { reason: 'update' })
      } catch (error) {
        console.warn('업데이트 전 백엔드 중지 실패, 설치 프로그램에 맡김', error)
      }
      try {
        await update.install()
      } catch (error) {
        // 설치에 실패하면 백엔드를 다시 띄워, 사용자가 백엔드 없는 화면에 머물지 않게 한다
        await invoke('start_backend_service').catch(() => undefined)
        throw error
      }
      const { relaunch } = await import('@tauri-apps/plugin-process')
      await relaunch()
    },
    close: () => update.close(),
  }
}

let automaticCheck: Promise<AppUpdate | null> | null = null

/** 운영 데스크톱 앱의 자동 확인: 알림을 끄면 확인하지 않고, 이미 최신이면 24시간 안에는 다시 확인하지 않는다. 새 버전을 발견했거나 확인에 실패했으면 다음에 열 때 다시 확인하되, 같은 버전은 하루에 한 번만 알린다. 오프라인/요청 제한 시에는 조용히 실패한다. */
export function maybeCheckForUpdate(): Promise<AppUpdate | null> {
  if (automaticCheck) return automaticCheck
  automaticCheck = runAutomaticCheck().finally(() => { automaticCheck = null })
  return automaticCheck
}

async function runAutomaticCheck(): Promise<AppUpdate | null> {
  if (!import.meta.env.PROD) return null
  if (!(await isDesktopMode())) return null
  let storage: Storage | null = null
  try { storage = localStorage } catch { storage = null }
  if (storage && !shouldCheckAutomatically(storage, Date.now())) return null
  try {
    const update = await checkForUpdate()
    if (storage) rememberSuccessfulCheck(storage, Date.now(), update ? 'available' : 'current')
    if (update && storage && !shouldRemind(storage, update.version, Date.now())) {
      void update.close().catch(() => undefined)
      return null
    }
    return update
  } catch {
    return null
  }
}

export const emptyProgress = (): ProgressSnap => ({ received: 0, total: 0, percent: null })
