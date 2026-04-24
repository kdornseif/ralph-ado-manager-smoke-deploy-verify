// Runtime env-config.js (injected by docker-entrypoint.sh) takes priority so
// operators can set VITE_API_BASE_URL at container start without rebuilding.
// Falls back to the build-time Vite env var, then to the Vite dev proxy path.
declare global {
  interface Window {
    __ENV__?: { VITE_API_BASE_URL?: string };
  }
}

export const API_BASE: string =
  window.__ENV__?.VITE_API_BASE_URL ??
  import.meta.env.VITE_API_BASE_URL ??
  "/api";
