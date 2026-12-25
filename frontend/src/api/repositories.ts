import type { IssueSnapshot, RepositoryOverview } from '../types/repository';

const apiBaseUrl = (import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000').replace(/\/+$/, '');

async function requestJson<T>(path: string, signal: AbortSignal | undefined, resourceName: string): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${apiBaseUrl}${path}`, { signal });
  } catch (error) {
    if (signal?.aborted) throw error;
    throw new Error('Could not reach the OpenSource IQ API. Confirm the FastAPI service is running.');
  }

  if (!response.ok) {
    let detail: string | undefined;
    try {
      const body: unknown = await response.json();
      if (typeof body === 'object' && body !== null && 'detail' in body && typeof body.detail === 'string') {
        detail = body.detail;
      }
    } catch {
      detail = undefined;
    }
    throw new Error(detail ?? `The ${resourceName} request failed (HTTP ${response.status}).`);
  }

  return (await response.json()) as T;
}

export function getRepositoryOverview(
  owner: string,
  repo: string,
  signal?: AbortSignal,
): Promise<RepositoryOverview> {
  return requestJson<RepositoryOverview>(
    `/api/repositories/${encodeURIComponent(owner)}/${encodeURIComponent(repo)}`,
    signal,
    'repository',
  );
}

export function getRepositoryIssues(owner: string, repo: string, signal?: AbortSignal): Promise<IssueSnapshot> {
  return requestJson<IssueSnapshot>(
    `/api/repositories/${encodeURIComponent(owner)}/${encodeURIComponent(repo)}/issues?limit=50`,
    signal,
    'issue',
  );
}
