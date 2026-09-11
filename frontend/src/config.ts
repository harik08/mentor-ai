const host = window.location.hostname;
const isLocal = host === 'localhost' || host === '127.0.0.1';

/**
 * In production the app is served by Apache from the same origin as the API,
 * so an empty base means "same origin" and no CORS preflight ever happens.
 */
export const API_BASE =
  (import.meta.env.VITE_API_BASE as string | undefined) ??
  (isLocal ? `${window.location.protocol}//${host}:8000` : '');
