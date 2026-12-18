/**
  * API 설정 관리자
  * 동적 백엔드 주소와 포트 설정을 처리
 */

export interface BackendServiceStatus {
  is_running?: boolean;
  port?: number;
  pid?: number | null;
  start_time?: number | null;
  crashed?: boolean;
  last_error?: string | null;
  error?: string | null;
}

export function isBackendCrashedStatus(status: BackendServiceStatus | null | undefined): boolean {
  if (!status || status.is_running) return false;
  return Boolean(status.crashed || status.last_error || status.error);
}

function extractCrashReason(payload: unknown): string | undefined {
  if (typeof payload === 'string' && payload.trim()) return payload.trim();
  if (payload && typeof payload === 'object') {
    const obj = payload as Record<string, unknown>;
    for (const key of ['last_error', 'error', 'message']) {
      if (typeof obj[key] === 'string' && (obj[key] as string).trim()) {
        return (obj[key] as string).trim();
      }
    }
  }
  return undefined;
}

interface ApiConfig {
  baseUrl: string;
  port: number;
  isReady: boolean;
  crashed: boolean;
  lastError?: string;
}

class ApiConfigManager {
  private static instance: ApiConfigManager;
  private config: ApiConfig = {
    baseUrl: '/api/v1',
    port: 0,
    isReady: false,
    crashed: false,
  };
  private listeners: Array<(config: ApiConfig) => void> = [];

  private constructor() {
    this.initializeConfig();
  }

  static getInstance(): ApiConfigManager {
    if (!ApiConfigManager.instance) {
      ApiConfigManager.instance = new ApiConfigManager();
    }
    return ApiConfigManager.instance;
  }

  private isTauriRuntime(): boolean {
    return typeof window !== 'undefined' && Boolean((window as any).__TAURI__ || (window as any).__TAURI_INTERNALS__);
  }

  private async initializeConfig() {
    // Tauri 환경인지 확인
    if (this.isTauriRuntime()) {
      try {
        // 백엔드 시작/크래시 이벤트 수신
        const { listen } = await import('@tauri-apps/api/event');

        await listen('backend-started', (event: any) => {
          const backendStatus = event.payload;
          if (backendStatus && backendStatus.port) {
            this.updateFromPort(backendStatus.port);
          }
        });

        await listen('backend-crashed', (event: any) => {
          this.markCrashed(extractCrashReason(event?.payload));
        });

        await this.syncServiceStatus();

        // 전역 변수에서 설정 가져오기 시도
        if (!this.config.isReady && !this.config.crashed && (window as any).__BACKEND_BASE__) {
          this.updateConfig({
            baseUrl: (window as any).__BACKEND_BASE__,
            port: this.extractPortFromUrl((window as any).__BACKEND_BASE__),
            isReady: true,
            crashed: false,
            lastError: undefined,
          });
        }
      } catch (error) {
        console.warn('Tauri 이벤트 리스너를 초기화할 수 없음:', error);
      }
    }
  }

  /** Query current sidecar status from Tauri so early boot crashes are never missed. */
  async syncServiceStatus(): Promise<BackendServiceStatus | null> {
    if (!this.isTauriRuntime()) return null;
    try {
      const { invoke } = await import('@tauri-apps/api/core');
      const backendStatus = await invoke('get_service_status') as BackendServiceStatus | null;
      if (backendStatus?.is_running && backendStatus?.port) {
        this.updateFromPort(backendStatus.port);
      } else if (isBackendCrashedStatus(backendStatus)) {
        this.markCrashed(backendStatus?.last_error || backendStatus?.error || undefined);
      }
      return backendStatus ?? null;
    } catch (error) {
      console.warn('백엔드 상태 동기화 실패:', error);
      return null;
    }
  }

  markCrashed(reason?: string) {
    this.updateConfig({
      isReady: false,
      crashed: true,
      lastError: reason,
    });
  }

  private updateFromPort(port: number) {
    this.updateConfig({
      baseUrl: `http://127.0.0.1:${port}/api/v1`,
      port,
      isReady: true,
      crashed: false,
      lastError: undefined,
    });
  }

  private extractPortFromUrl(url: string): number {
    const match = url.match(/:(\d+)/);
    return match ? parseInt(match[1], 10) : 0;
  }

  private updateConfig(newConfig: Partial<ApiConfig>) {
    this.config = { ...this.config, ...newConfig };
    this.notifyListeners();
  }

  private notifyListeners() {
    // waitForReady의 리스너는 콜백 안에서 스스로를 제거함. 원본 배열을 바로 forEach하면 다음 리스너를 건너뛰어,
    // 콜드 스타트 때 대기열의 2번째, 4번째… 요청이 30초 타임아웃까지 기다렸다가 나가게 됨(설정 페이지가 느리게 열리던 원인)
    [...this.listeners].forEach(listener => listener(this.config));
  }

  /**
    * 현재 API 설정 가져오기
   */
  getConfig(): ApiConfig {
    return { ...this.config };
  }

  /**
    * API 기본 URL 가져오기
   */
  getBaseUrl(): string {
    return this.config.baseUrl;
  }

  /**
    * API가 준비되었는지 확인
   */
  isReady(): boolean {
    return this.config.isReady;
  }

  /**
    * 백엔드가 크래시 상태인지 확인
   */
  isCrashed(): boolean {
    return this.config.crashed;
  }

  getLastError(): string | undefined {
    return this.config.lastError;
  }

  /**
    * 설정 변경 리스너 추가
   */
  addListener(listener: (config: ApiConfig) => void): () => void {
    this.listeners.push(listener);
    return () => {
      const index = this.listeners.indexOf(listener);
      if (index > -1) {
        this.listeners.splice(index, 1);
      }
    };
  }

  /**
    * API 준비 대기
   */
  async waitForReady(timeout: number = 30000, signal?: AbortSignal): Promise<boolean> {
    if (this.isReady()) {
      return true;
    }
    if (signal?.aborted) return false;

    return new Promise((resolve) => {
      const done = (ready: boolean) => {
        clearTimeout(timeoutId);
        removeListener();
        signal?.removeEventListener('abort', onAbort);
        resolve(ready);
      };
      const onAbort = () => done(false);
      const timeoutId = setTimeout(() => done(false), timeout);
      const removeListener = this.addListener((config) => {
        if (config.isReady) done(true);
      });
      signal?.addEventListener('abort', onAbort, { once: true });
    });
  }

  /**
    * 전체 API URL 구성
   */
  buildUrl(path: string): string {
    const normalizedPath = path.startsWith('/') ? path : `/${path}`;
    return `${this.config.baseUrl}${normalizedPath}`;
  }
}

// 싱글턴 인스턴스 내보내기
export const apiConfigManager = ApiConfigManager.getInstance();

// 편의 함수 내보내기
export const isApiReady = () => apiConfigManager.isReady();
export const waitForApiReady = (timeout?: number) => apiConfigManager.waitForReady(timeout);
export const buildApiUrl = (path: string) => apiConfigManager.buildUrl(path);
