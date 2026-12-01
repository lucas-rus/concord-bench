/**
 * Minimal HTTP helper so relative `fetch("/api/...")` calls resolve against
 * `baseUrl` in Node tests while keeping idiomatic relative paths in `api.ts`.
 */

const originalFetch = globalThis.fetch.bind(globalThis);
let configuredBaseUrl = "";

export function setApiBaseUrl(baseUrl: string): void {
  configuredBaseUrl = baseUrl.replace(/\/+$/, "");
  globalThis.fetch = ((input: RequestInfo | URL, init?: RequestInit) => {
    if (typeof input === "string" && input.startsWith("/") && configuredBaseUrl) {
      return originalFetch(`${configuredBaseUrl}${input}`, init);
    }
    return originalFetch(input, init);
  }) as typeof fetch;
}

export function resetApiBaseUrl(): void {
  configuredBaseUrl = "";
  globalThis.fetch = originalFetch;
}

export async function parseJson<T>(res: Response): Promise<T> {
  const data = (await res.json()) as T & { error?: string };
  if (!res.ok) {
    throw new Error(data.error ?? `HTTP ${res.status}`);
  }
  return data;
}
