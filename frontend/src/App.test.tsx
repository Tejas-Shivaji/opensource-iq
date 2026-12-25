import { cleanup, fireEvent, render, screen, within } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import App from './App';

const repository = {
  full_name: 'datazip-inc/olake-go',
  description: 'OpenLake connectors written in Go.',
  html_url: 'https://github.com/datazip-inc/olake-go',
  stargazers_count: 128,
  open_issues_count: 14,
  forks_count: 21,
  default_branch: 'master',
  language: 'Go',
  updated_at: '2026-12-20T10:30:00Z',
};

const issueSnapshot = {
  repository_full_name: 'datazip-inc/olake-go',
  synced_at: '2026-12-23T15:30:00Z',
  stale: false,
  issues: [
    {
      number: 1613,
      title: 'Unify backfill and incremental cursor encoding',
      html_url: 'https://github.com/datazip-inc/olake-go/issues/1613',
      state: 'open',
      comments: 3,
      created_at: '2026-12-18T14:56:26Z',
      updated_at: '2026-12-23T15:24:46Z',
      labels: [{ name: 'todo', color: '00B0D8' }],
    },
    {
      number: 1642,
      title: 'Keep selected SQL columns in the output schema',
      html_url: 'https://github.com/datazip-inc/olake-go/issues/1642',
      state: 'open',
      comments: 2,
      created_at: '2026-12-23T13:03:08Z',
      updated_at: '2026-12-23T13:31:22Z',
      labels: [{ name: 'bug', color: 'd73a4a' }],
    },
  ],
};

function response(body: unknown, status = 200): Response {
  return { ok: status >= 200 && status < 300, status, json: async () => body } as Response;
}

function mockApi(issueBody: unknown = issueSnapshot, issueStatus = 200) {
  vi.mocked(fetch).mockImplementation(async (input) => {
    const url = String(input);
    return url.includes('/issues?limit=50') ? response(issueBody, issueStatus) : response(repository);
  });
}

describe('repository overview dashboard', () => {
  beforeEach(() => {
    vi.stubGlobal('fetch', vi.fn());
  });

  afterEach(() => {
    cleanup();
    vi.unstubAllGlobals();
  });

  it('shows loading states while repository requests are in flight', () => {
    vi.mocked(fetch).mockReturnValue(new Promise<Response>(() => undefined));

    render(<App />);

    expect(screen.getByRole('article', { name: 'Stars: loading' })).toBeInTheDocument();
    expect(screen.getByText('Requesting current metadata from GitHub…')).toBeInTheDocument();
    expect(screen.getByText('Loading open issues from GitHub…')).toBeInTheDocument();
  });

  it('renders repository and issue data returned by the FastAPI service', async () => {
    mockApi();

    render(<App />);

    expect(await screen.findByRole('article', { name: 'Stars: 128' })).toBeInTheDocument();
    expect(screen.getByRole('article', { name: 'Issues + PRs: 14' })).toBeInTheDocument();
    expect(screen.getByRole('article', { name: 'Forks: 21' })).toBeInTheDocument();
    expect(screen.getByText('OpenLake connectors written in Go.')).toBeInTheDocument();
    expect(screen.getByText('master')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: /#1613 Unify backfill/ })).toHaveAttribute(
      'href',
      'https://github.com/datazip-inc/olake-go/issues/1613',
    );
    expect(screen.getByText('3 comments')).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText('Label'), { target: { value: 'bug' } });
    const issueList = screen.getByRole('list', { name: 'Open issues' });
    expect(within(issueList).getByRole('link', { name: /#1642 Keep selected SQL columns/ })).toBeInTheDocument();
    expect(within(issueList).queryByRole('link', { name: /#1613 Unify backfill/ })).not.toBeInTheDocument();
  });

  it('shows the API error and does not render unavailable issue data as facts', async () => {
    mockApi({ detail: 'GitHub API rate limit reached.' }, 429);

    render(<App />);

    expect(await screen.findByRole('alert')).toHaveTextContent('GitHub API rate limit reached.');
    expect(screen.getByRole('article', { name: 'Stars: 128' })).toBeInTheDocument();
    expect(screen.getByRole('article', { name: 'Issues + PRs: 14' })).toBeInTheDocument();
    expect(screen.queryByRole('list', { name: 'Open issues' })).not.toBeInTheDocument();
  });

  it('marks a saved issue snapshot as stale when the backend serves its cache', async () => {
    mockApi({ ...issueSnapshot, stale: true });

    render(<App />);

    expect(await screen.findByText(/Showing the last saved snapshot/)).toBeInTheDocument();
    expect(screen.getByRole('list', { name: 'Open issues' })).toBeInTheDocument();
  });
});
