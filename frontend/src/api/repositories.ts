import type { IssueSnapshot, RepositoryOverview } from '../types/repository';
import type { IntelligenceResources } from '../types/intelligence';
import type { ContributionPlan, ExplorerResponse, IssueRef, PRReport, Progress, WorkspaceEntry } from '../types/product';
import { demoFallback } from './demoSnapshot';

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
    if (response.status === 429 || response.status === 503) {
      const fallback = await demoFallback<T>(path, signal);
      if (fallback !== undefined) return fallback;
    }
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

export function getIntelligence<K extends keyof IntelligenceResources>(
  owner: string, repo: string, resource: K, signal?: AbortSignal,
): Promise<IntelligenceResources[K]> {
  return requestJson<IntelligenceResources[K]>(
    `/api/repositories/${encodeURIComponent(owner)}/${encodeURIComponent(repo)}/${resource}`,
    signal, resource,
  );
}

async function productRequest<T>(path: string, method = 'GET', body?: unknown, signal?: AbortSignal): Promise<T> {
  let response: Response;
  try {
    response = await fetch(apiBaseUrl + path, {
      method, signal, headers: body === undefined ? undefined : { 'Content-Type': 'application/json' },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch (error) {
    if (signal?.aborted) throw error;
    throw new Error('Could not reach the OpenSource IQ API.');
  }
  if (!response.ok) {
    if (method === 'GET' && (response.status === 429 || response.status === 503)) {
      const fallback = await demoFallback<T>(path, signal);
      if (fallback !== undefined) return fallback;
    }
    const data = await response.json().catch(() => null) as { detail?: unknown } | null;
    throw new Error(typeof data?.detail === 'string' ? data.detail : 'Request failed (' + response.status + ').');
  }
  return response.status === 204 ? undefined as T : await response.json() as T;
}

export const productApi = {
  issues: (owner: string, repo: string, state: string, signal?: AbortSignal) =>
    productRequest<ExplorerResponse>('/api/repositories/' + encodeURIComponent(owner) + '/' + encodeURIComponent(repo)
      + '/issue-explorer?state=' + encodeURIComponent(state) + '&limit=100', 'GET', undefined, signal),
  plan: (issue: IssueRef) => productRequest<ContributionPlan>('/api/plans', 'POST', issue),
  readiness: (url: string, description: string) => productRequest<PRReport>('/api/pr-readiness', 'POST', {
    url: url.trim() || null, description: description.trim() || null,
  }),
  workspace: (signal?: AbortSignal) => productRequest<WorkspaceEntry[]>('/api/workspace', 'GET', undefined, signal),
  save: (issue: IssueRef, plan?: ContributionPlan) => productRequest<WorkspaceEntry>('/api/workspace', 'POST', {
    kind: plan ? 'plan' : 'issue', issue, plan: plan ?? null,
  }),
  progress: (id: number, progress: Progress) => productRequest<WorkspaceEntry>('/api/workspace/' + id, 'PATCH', { progress }),
  remove: (id: number) => productRequest<void>('/api/workspace/' + id, 'DELETE'),
};
