import type { IssueSnapshot, RepositoryOverview } from '../types/repository';
import type { ExploredIssue, ExplorerResponse } from '../types/product';
import type { IntelligenceResources } from '../types/intelligence';

interface DemoSnapshot {
  source: string;
  snapshot_at: string;
  overview: RepositoryOverview;
  issues: ExploredIssue[];
  intelligence: Partial<IntelligenceResources>;
}

let snapshotRequest: Promise<DemoSnapshot | undefined> | undefined;

// Only the public deployment may use this captured, explicitly dated fallback.
// Other repositories and non-open issue queries must use the live API.
export async function demoFallback<T>(path: string, signal?: AbortSignal): Promise<T | undefined> {
  if (import.meta.env.VITE_PUBLIC_DEMO_MODE !== '1') return undefined;
  const match = /^\/api\/repositories\/datazip-inc\/olake-go(?:\/(issues|issue-explorer|readme|tree|languages|contribution-guide|setup))?(?:\?(.*))?$/i.exec(path);
  if (!match) return undefined;
  const query = new URLSearchParams(match[2] ?? '');
  if (match[1] === 'issue-explorer' && (query.get('state') ?? 'open') !== 'open') return undefined;
  snapshotRequest ??= fetch('/olake-snapshot.json')
    .then(async response => response.ok ? await response.json() as DemoSnapshot : undefined)
    .catch(() => { snapshotRequest = undefined; return undefined; });
  const snapshot = await snapshotRequest;
  if (signal?.aborted || !snapshot || snapshot.source !== 'https://github.com/datazip-inc/olake-go') return undefined;
  if (!match[1]) return { ...snapshot.overview, snapshot_at: snapshot.snapshot_at } as T;
  const resource = match[1] as keyof IntelligenceResources;
  if (resource in snapshot.intelligence) {
    return { ...snapshot.intelligence[resource], snapshot_at: snapshot.snapshot_at } as T;
  }
  if (match[1] !== 'issues' && match[1] !== 'issue-explorer') return undefined;
  const requested = Number(query.get('limit') ?? 50);
  const limit = Number.isFinite(requested) ? Math.max(1, Math.min(100, Math.floor(requested))) : 50;
  const issues = snapshot.issues.slice(0, limit);
  if (match[1] === 'issues') {
    const result: IssueSnapshot = {
      repository_full_name: snapshot.overview.full_name, synced_at: snapshot.snapshot_at,
      stale: true, issues: issues.map(item => item.issue),
    };
    return result as T;
  }
  const result: ExplorerResponse = {
    issues, state: 'open', limit: Math.min(limit, snapshot.issues.length), stale: true, synced_at: snapshot.snapshot_at,
  };
  return result as T;
}
