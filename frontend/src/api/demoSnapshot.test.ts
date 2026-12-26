import { afterEach, describe, expect, it, vi } from 'vitest';

afterEach(() => {
  vi.unstubAllEnvs();
  vi.unstubAllGlobals();
  vi.resetModules();
});

describe('public demo snapshots', () => {
  it('only serves dated, captured data for the default public repository', async () => {
    vi.stubEnv('VITE_PUBLIC_DEMO_MODE', '1');
    const snapshot = {
      source: 'https://github.com/datazip-inc/olake-go', snapshot_at: '2026-12-25T00:00:00Z',
      overview: { full_name: 'datazip-inc/olake-go' },
      issues: [{ issue: { number: 1 }, suitability: { kind: 'unspecified', reasons: [] } }],
      intelligence: { languages: { total_bytes: 10, languages: [] } },
    };
    const fetchMock = vi.fn().mockResolvedValue({ ok: true, json: async () => snapshot });
    vi.stubGlobal('fetch', fetchMock);
    const { demoFallback } = await import('./demoSnapshot');
    expect(await demoFallback('/api/repositories/datazip-inc/olake-go')).toMatchObject({
      full_name: 'datazip-inc/olake-go', snapshot_at: snapshot.snapshot_at,
    });
    expect(await demoFallback('/api/repositories/datazip-inc/olake-go/issue-explorer?state=open&limit=100'))
      .toMatchObject({ stale: true, synced_at: snapshot.snapshot_at, limit: 1 });
    expect(await demoFallback('/api/repositories/datazip-inc/olake-go/languages'))
      .toMatchObject({ total_bytes: 10, snapshot_at: snapshot.snapshot_at });
    expect(await demoFallback('/api/repositories/datazip-inc/olake-go/issue-explorer?state=closed')).toBeUndefined();
    expect(await demoFallback('/api/repositories/other/repo')).toBeUndefined();
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });

  it('never substitutes snapshots in local mode', async () => {
    vi.stubEnv('VITE_PUBLIC_DEMO_MODE', '0');
    const fetchMock = vi.fn();
    vi.stubGlobal('fetch', fetchMock);
    const { demoFallback } = await import('./demoSnapshot');
    expect(await demoFallback('/api/repositories/datazip-inc/olake-go')).toBeUndefined();
    expect(fetchMock).not.toHaveBeenCalled();
  });
});
