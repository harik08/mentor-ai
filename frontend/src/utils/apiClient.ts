export class ApiError extends Error {
    status: number;
    details?: unknown;

    constructor(message: string, status = 0, details?: unknown) {
        super(message);
        this.name = 'ApiError';
        this.status = status;
        this.details = details;
    }
}

export interface RetryOptions {
    retries?: number;
    retryDelayMs?: number;
    idempotent?: boolean;
}

const RETRYABLE_STATUS = new Set([408, 425, 429, 500, 502, 503, 504]);

export async function privateFetch(input: RequestInfo | URL, init: RequestInit = {}): Promise<Response> {
    const method = (init.method || 'GET').toUpperCase();
    const headers = new Headers(init.headers);
    if (method !== 'GET' && method !== 'HEAD') headers.set('X-Mentor-Request', '1');
    const response = await fetch(input, { ...init, headers, credentials: 'include' });
    if (response.status === 401) window.dispatchEvent(new Event('mentor-session-expired'));
    return response;
}

function sleep(ms: number): Promise<void> {
    return new Promise((resolve) => setTimeout(resolve, ms));
}

async function buildApiError(response: Response): Promise<ApiError> {
    const status = response.status;
    const contentType = response.headers.get('content-type') || '';

    if (contentType.includes('application/json')) {
        try {
            const data = await response.json();
            const message =
                (typeof data?.detail === 'string' && data.detail) ||
                (typeof data?.message === 'string' && data.message) ||
                `Request failed with status ${status}`;
            return new ApiError(message, status, data);
        } catch {
            return new ApiError(`Request failed with status ${status}`, status);
        }
    }

    try {
        const text = await response.text();
        return new ApiError(text || `Request failed with status ${status}`, status);
    } catch {
        return new ApiError(`Request failed with status ${status}`, status);
    }
}

export function getErrorMessage(error: unknown, fallback: string): string {
    if (error instanceof ApiError) {
        return error.message || fallback;
    }
    if (error instanceof Error) {
        return error.message || fallback;
    }
    return fallback;
}

export async function fetchWithRetry(
    input: RequestInfo | URL,
    init: RequestInit = {},
    options: RetryOptions = {},
): Promise<Response> {
    const method = (init.method || 'GET').toUpperCase();
    const isIdempotentMethod = method === 'GET' || method === 'HEAD';
    const isExplicitlyIdempotent = options.idempotent === true;
    const defaultRetries = (isIdempotentMethod || isExplicitlyIdempotent) ? 1 : 0;
    const retries = options.retries !== undefined ? options.retries : defaultRetries;
    const retryDelayMs = options.retryDelayMs ?? 500;

    for (let attempt = 0; attempt <= retries; attempt += 1) {
        try {
            const response = await privateFetch(input, init);
            if (response.ok) {
                return response;
            }

            const error = await buildApiError(response);
            const shouldRetry = RETRYABLE_STATUS.has(response.status) && attempt < retries;
            if (!shouldRetry) {
                throw error;
            }
        } catch (error) {
            const isAbort = error instanceof Error && error.name === 'AbortError';
            if (isAbort) {
                throw error;
            }
            if (error instanceof ApiError && !RETRYABLE_STATUS.has(error.status)) {
                throw error;
            }
            if (attempt >= retries) {
                throw error;
            }
        }

        await sleep(retryDelayMs * (attempt + 1));
    }

    throw new ApiError('Request failed after retries');
}

export async function fetchJsonWithRetry<T>(
    input: RequestInfo | URL,
    init: RequestInit = {},
    options: RetryOptions = {},
): Promise<T> {
    const response = await fetchWithRetry(input, init, options);
    return response.json() as Promise<T>;
}
