import { defineConfig, loadEnv } from 'vite'
import react from '@vitejs/plugin-react'
import { sentryVitePlugin } from '@sentry/vite-plugin'
import { readFileSync } from 'node:fs'
import { fileURLToPath, URL } from 'node:url'

// https://vitejs.dev/config/
export default defineConfig(({ mode, command }) => {
  const isProduction = mode === 'production'
  const root = fileURLToPath(new URL('.', import.meta.url))
  const env = loadEnv(mode, root, '')
  // Build-only token file; never expose SENTRY_* values via Vite's client env.
  const sentryEnv = loadEnv('sentry-build-plugin', root, 'SENTRY_')
  const authToken = sentryEnv.SENTRY_AUTH_TOKEN?.trim()
  const uploadRequested = sentryEnv.SENTRY_UPLOAD_SOURCEMAPS
  const uploadSourceMaps = command === 'build' &&
    (uploadRequested === 'true' || (uploadRequested !== 'false' && Boolean(authToken)))
  if (uploadSourceMaps && !authToken) {
    throw new Error('SENTRY_AUTH_TOKEN is required when SENTRY_UPLOAD_SOURCEMAPS=true')
  }
  const desktopVersion = JSON.parse(readFileSync(new URL('../src-tauri/tauri.conf.json', import.meta.url), 'utf8')).version
  const appVersion = env.VITE_APP_VERSION || desktopVersion
  
  return {
    plugins: [
      react(),
      ...(uploadSourceMaps ? [sentryVitePlugin({
        org: sentryEnv.SENTRY_ORG || 'autoclip-ts',
        project: sentryEnv.SENTRY_PROJECT || 'autoclip-frontend',
        authToken,
        telemetry: false,
        release: {
          // Must match src/desktop/sentry.ts exactly.
          name: `autoclip-frontend@${appVersion}`,
          inject: false,
        },
        sourcemaps: {
          assets: `${root}dist/**`,
          filesToDeleteAfterUpload: [`${root}dist/**/*.map`],
        },
      })] : []),
    ],
    define: {
      'import.meta.env.VITE_APP_VERSION': JSON.stringify(appVersion),
    },
    base: isProduction ? './' : '/', // 프로덕션 환경에서는 상대 경로 사용
    optimizeDeps: {
      include: ['@tauri-apps/api', '@tauri-apps/api/dialog']
    },
    build: {
      sourcemap: uploadSourceMaps ? 'hidden' : false,
      assetsInlineLimit: 4096,
      chunkSizeWarningLimit: 1600,
      rollupOptions: {
        external: [],
        // NOTE: do NOT hand-split React and antd into separate vendor chunks.
        // antd's top-level code calls React.createContext at module-eval time;
        // when React and antd are in different chunks, the chunk load order is
        // not guaranteed and antd can evaluate before React's CJS-interop is
        // initialized, leaving `React` undefined → "Cannot read properties of
        // undefined (reading 'createContext')" → blank/black screen. Letting
        // Rollup decide chunking keeps React's evaluation ordered correctly.
      },
      // 프로덕션 환경에서는 Service Worker 비활성화
      serviceWorker: false
    },
    resolve: {
      alias: {
        '@': fileURLToPath(new URL('./src', import.meta.url)),
        '@provider-presets': fileURLToPath(new URL('../backend/presets/provider_presets.json', import.meta.url)),
        '@provider-quality': fileURLToPath(new URL('../backend/presets/provider_quality.json', import.meta.url)),
        '@event-catalog': fileURLToPath(new URL('../backend/core/event_catalog.json', import.meta.url)),
        '@failure-messages': fileURLToPath(new URL('../backend/core/failure_messages.json', import.meta.url)),
      },
    },
    server: {
      port: 3000,
      strictPort: true, // 포트가 사용 중이면 자동 전환하지 않고 오류를 냄
      fs: {
        allow: ['..'] // dev 모드에서 ../backend/assets/example 커버 등 공유 정적 리소스 읽기 허용
      },
      hmr: {
        overlay: false // 오류 오버레이 비활성화
      },
      proxy: {
        '/api': {
          // Override when the desktop backend (random port) is running: BACKEND_URL=http://127.0.0.1:PORT npm run dev
          target: process.env.BACKEND_URL || 'http://localhost:8000',
          changeOrigin: true
        }
      }
    }
  }
})
