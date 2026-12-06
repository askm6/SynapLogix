/**
 * Minimal fetch wrapper for the FastAPI backend (section 5.6: 400, 404, 422 and 500 carry a message and a
 * field). Every response is checked against its schema (schemas.ts); a request that gets no answer in
 * 30 seconds is aborted, or in the time a call asks for (generating the largest scenario takes longer).
 */
import type { ZodType } from 'zod';

export class ApiError extends Error {
  readonly status: number;
  readonly field?: string;

  constructor(status: number, message: string, field?: string) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.field = field;
  }
}

const BASE_URL = (import.meta.env.VITE_API_URL ?? 'http://localhost:8000').replace(/\/$/, '');

type Query = Record<string, string | number | undefined>;

const TIMEOUT_MS = 30_000;

function buildUrl(path: string, query?: Query): string {
  const url = new URL(BASE_URL + path, window.location.origin);
  for (const [key, value] of Object.entries(query ?? {})) {
    if (value !== undefined) url.searchParams.set(key, String(value));
  }
  return url.toString();
}

async function request<T>(
  method: string,
  path: string,
  schema: ZodType<T> | null,
  body?: unknown,
  query?: Query,
  timeoutMs = TIMEOUT_MS,
): Promise<T> {
  let response: Response;
  try {
    response = await fetch(buildUrl(path, query), {
      method,
      headers: body === undefined ? undefined : { 'Content-Type': 'application/json' },
      body: body === undefined ? undefined : JSON.stringify(body),
      signal: AbortSignal.timeout(timeoutMs),
    });
  } catch (error) {
    throw new ApiError(0, (error as Error).name === 'TimeoutError' ? 'timeout' : 'network');
  }
  if (!response.ok) {
    // FastAPI returns {"detail": "..."} or {"detail": {"message": "...", "field": "..."}}.
    let message = response.statusText;
    let field: string | undefined;
    try {
      const data = await response.json();
      const detail = data?.detail;
      if (typeof detail === 'string') message = detail;
      else if (detail && typeof detail === 'object') {
        message = detail.message ?? message;
        field = detail.field;
      }
    } catch {
      /* body was not JSON */
    }
    throw new ApiError(response.status, message, field);
  }
  if (response.status === 204 || schema === null) return undefined as T;
  const data: unknown = await response.json();
  const parsed = schema.safeParse(data);
  if (!parsed.success) {
    // The backend answered, but not with the shape of the contract: name the endpoint and the fields.
    const fields = parsed.error.issues
      .slice(0, 5)
      .map((issue) => `${issue.path.join('.') || '(root)'}: ${issue.message}`)
      .join('; ');
    console.error(`API contract mismatch on ${method} ${path}`, parsed.error.issues);
    throw new ApiError(502, `contract: ${method} ${path} → ${fields}`);
  }
  return parsed.data;
}

export const http = {
  get: <T>(path: string, schema: ZodType<T>, query?: Query) =>
    request<T>('GET', path, schema, undefined, query),
  post: <T>(path: string, schema: ZodType<T>, body?: unknown, timeoutMs?: number) =>
    request<T>('POST', path, schema, body, undefined, timeoutMs),
  delete: (path: string) => request<void>('DELETE', path, null),
};
