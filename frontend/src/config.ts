/**
 * In production the app is served by Apache from the same origin as the API,
 * so an empty base means "same origin" and no CORS preflight ever happens.
 */
export const API_BASE =
  (import.meta.env.VITE_API_BASE as string | undefined) ??
  '';
