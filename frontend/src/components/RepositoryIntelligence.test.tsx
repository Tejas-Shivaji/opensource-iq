import { cleanup, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { RepositoryIntelligence } from './RepositoryIntelligence';

const api = vi.hoisted(() => ({ getIntelligence: vi.fn() }));
vi.mock('../api/repositories', () => ({ getIntelligence: api.getIntelligence }));

const source = 'https://github.com/org/repo/blob/main/README.md';
const document = { path: 'README.md', content: '# Actual heading\n\n[Docs](https://example.com)\n\n<script>alert(1)</script>', source_url: source };
function renderPanel() {
  return render(<RepositoryIntelligence repository={null} owner="org" repo="repo" />);
}

beforeEach(() => { api.getIntelligence.mockReset(); });
afterEach(() => { cleanup(); });

describe('repository intelligence', () => {
  it('renders sourced Markdown safely and supports keyboard tabs', async () => {
    api.getIntelligence.mockResolvedValue({ document });
    const user = userEvent.setup();
    const { container } = renderPanel();
    screen.getByRole('tab', { name: 'Overview' }).focus();
    await user.keyboard('{ArrowRight}');
    expect(await screen.findByRole('heading', { name: 'Actual heading' })).toBeInTheDocument();
    expect(screen.getByRole('link', { name: /View source/ })).toHaveAttribute('href', source);
    expect(screen.getByRole('link', { name: 'Docs' })).toHaveAttribute('href', 'https://example.com/');
    expect(container.querySelector('script')).toBeNull();
    expect(screen.getByRole('tab', { name: 'README' })).toHaveAttribute('aria-selected', 'true');
  });

  it('shows loading, errors, retry and missing documentation', async () => {
    let reject: (reason: Error) => void = () => {};
    api.getIntelligence.mockReturnValueOnce(new Promise((_, fail) => { reject = fail; }))
      .mockResolvedValueOnce({ document: null });
    const user = userEvent.setup();
    renderPanel();
    await user.click(screen.getByRole('tab', { name: 'README' }));
    expect(screen.getByRole('status')).toHaveTextContent('Loading');
    reject(new Error('Rate limited'));
    expect(await screen.findByRole('alert')).toHaveTextContent('Rate limited');
    await user.click(screen.getByRole('button', { name: 'Retry' }));
    expect(await screen.findByText('No README was found.')).toBeInTheDocument();
  });

  it('shows missing guides and warns about truncated discovery', async () => {
    api.getIntelligence.mockResolvedValue({ guides: [], tree_truncated: true, results_limited: false });
    const user = userEvent.setup();
    renderPanel();
    await user.click(screen.getByRole('tab', { name: 'Contribution Guide' }));
    expect(await screen.findByText(/No contribution guide/)).toBeInTheDocument();
    expect(screen.getByText(/tree was truncated/)).toBeInTheDocument();
  });

  it('expands directories, navigates and links files to GitHub', async () => {
    api.getIntelligence.mockResolvedValue({ branch: 'main', truncated: true, entries: [
      { path: 'src', type: 'tree', source_url: 'https://github.com/org/repo/tree/main/src' },
      { path: 'src/main.go', type: 'blob', source_url: 'https://github.com/org/repo/blob/main/src/main.go' },
    ] });
    const user = userEvent.setup();
    renderPanel();
    await user.click(screen.getByRole('tab', { name: 'File Explorer' }));
    await user.click(await screen.findByRole('button', { name: 'Expand src' }));
    expect(screen.getByRole('link', { name: /main.go/ })).toHaveAttribute('href', 'https://github.com/org/repo/blob/main/src/main.go');
    await user.click(screen.getByRole('button', { name: 'Collapse src' }));
    expect(screen.queryByRole('link', { name: /main.go/ })).not.toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'src/' }));
    expect(screen.getByRole('navigation', { name: 'File explorer path' })).toHaveTextContent('src');
    expect(screen.getByRole('link', { name: /main.go/ })).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Root' }));
    expect(await screen.findByRole('button', { name: 'src/' })).toBeInTheDocument();
  });

  it('displays actual language values and sourced setup sections', async () => {
    api.getIntelligence.mockImplementation((_, __, resource) => Promise.resolve(resource === 'languages'
      ? { total_bytes: 100, languages: [{ name: 'Go', bytes: 75, percentage: 75 }, { name: 'Python', bytes: 25, percentage: 25 }] }
      : { instructions: [{ category: 'tests', text: 'Run tests', source_path: 'README.md', source_url: source }],
        sources: ['README.md'], discovery_limited: false, extraction_limited: false }));
    const user = userEvent.setup();
    renderPanel();
    await user.click(screen.getByRole('tab', { name: 'Languages' }));
    expect(await screen.findByText('75 bytes · 75%')).toBeInTheDocument();
    await user.click(screen.getByRole('tab', { name: 'Setup & Testing' }));
    expect(await screen.findByText('Run tests')).toBeInTheDocument();
    expect(screen.getAllByText(/Not documented/)).toHaveLength(3);
    const tests = screen.getByRole('heading', { name: 'Tests' }).parentElement!;
    expect(within(tests).getByRole('link', { name: /README.md/ })).toHaveAttribute('href', source);
  });

  it('shows an empty language response without placeholder metrics', async () => {
    api.getIntelligence.mockResolvedValue({ total_bytes: 0, languages: [] });
    const user = userEvent.setup();
    renderPanel();
    await user.click(screen.getByRole('tab', { name: 'Languages' }));
    await waitFor(() => expect(screen.getByText('GitHub returned no language data.')).toBeInTheDocument());
  });
});
