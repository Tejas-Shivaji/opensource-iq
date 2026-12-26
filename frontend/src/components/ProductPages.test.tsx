import { cleanup, render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { ContributionPlanner, MyWorkspace, PRReadiness, SmartIssueExplorer } from './ProductPages';

const api = vi.hoisted(() => ({
  issues: vi.fn(), plan: vi.fn(), readiness: vi.fn(), workspace: vi.fn(),
  save: vi.fn(), progress: vi.fn(), remove: vi.fn(),
}));
vi.mock('../api/repositories', () => ({ productApi: api }));

const ref = { owner: 'org', repo: 'repo', number: 12 };
const issue = {
  number: 12, title: 'Cursor encoding', body: 'Steps to reproduce a cursor failure',
  html_url: 'https://github.com/org/repo/issues/12', state: 'open', comments: 3,
  created_at: '2026-01-01T00:00:00Z', updated_at: '2026-01-02T00:00:00Z',
  labels: [{ name: 'good first issue', color: null }],
};
const plan = {
  issue: ref, issue_title: issue.title, issue_url: issue.html_url, context_note: 'Retrieved source excerpts.',
  draft: { summary: 'Investigate cursor', explanation: 'A reported problem', concepts: ['Serialization'],
    evidence_ids: ['E1'], steps: ['Inspect encoder'], tests: ['Add regression test'], risks: ['Compatibility'], questions: ['Which format?'] },
  evidence: [{ id: 'E1', path: 'cursor.go', source_url: 'https://github.com/org/repo/blob/main/cursor.go', excerpt: 'func Cursor() {}' }],
};
beforeEach(() => { Object.values(api).forEach(mock => mock.mockReset()); });
afterEach(() => { cleanup(); vi.restoreAllMocks(); });

describe('product flows', () => {
  it('hides write actions in the public demo', async () => {
    api.issues.mockResolvedValue({ issues: [{ issue, suitability: { kind: 'explicit_label', reasons: ['Maintainer label'] } }] });
    render(<SmartIssueExplorer owner="org" repo="repo" onPlan={vi.fn()} readOnly />);
    expect(await screen.findByText('Maintainer label')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Save issue' })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Plan contribution' })).not.toBeInTheDocument();
  });

  it('filters issues, explains labels, and opens or saves a real issue reference', async () => {
    api.issues.mockResolvedValue({ issues: [{ issue, suitability: { kind: 'explicit_label', reasons: ['Maintainer label'] } }] });
    api.save.mockResolvedValue({});
    const onPlan = vi.fn();
    const user = userEvent.setup();
    render(<SmartIssueExplorer owner="org" repo="repo" onPlan={onPlan} />);
    expect(await screen.findByText('Maintainer label')).toBeInTheDocument();
    await user.type(screen.getByLabelText('Search title and description'), 'reproduce');
    expect(screen.getByText('Beginner label', { selector: 'strong' })).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Plan contribution' }));
    expect(onPlan).toHaveBeenCalledWith(ref);
    await user.click(screen.getByRole('button', { name: 'Save issue' }));
    expect(api.save).toHaveBeenCalledWith(ref);
    await user.type(screen.getByLabelText('Search title and description'), ' absent');
    expect(screen.getByText('No issues match these filters.')).toBeInTheDocument();
  });

  it('generates and saves a plan with source evidence', async () => {
    api.plan.mockResolvedValue(plan);
    api.save.mockResolvedValue({});
    const user = userEvent.setup();
    render(<ContributionPlanner owner="org" repo="repo" selected={ref} initialPlan={null} />);
    await user.click(screen.getByRole('button', { name: 'Generate plan' }));
    expect(await screen.findByText('Investigate cursor')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: /cursor.go/ })).toHaveAttribute('href', plan.evidence[0].source_url);
    await user.click(screen.getByRole('button', { name: 'Save plan' }));
    expect(api.save).toHaveBeenCalledWith(ref, plan);
  });

  it('reports provider failure without inventing a plan', async () => {
    api.plan.mockRejectedValue(new Error('Configure GEMINI_API_KEY'));
    const user = userEvent.setup();
    render(<ContributionPlanner owner="org" repo="repo" selected={ref} initialPlan={null} />);
    await user.click(screen.getByRole('button', { name: 'Generate plan' }));
    expect(await screen.findByText('Configure GEMINI_API_KEY')).toBeInTheDocument();
    expect(screen.queryByText('Verified source excerpts')).not.toBeInTheDocument();
  });

  it('checks a PR description and shows explicit limitations', async () => {
    api.readiness.mockResolvedValue({ title: null, source_url: null, linked_issues: [],
      checks: [{ name: 'Testing details', status: 'missing', explanation: 'Describe tests.' }],
      suggestions: ['Add testing details.'], limitations: ['Tests were not executed.'] });
    const user = userEvent.setup();
    render(<PRReadiness />);
    await user.type(screen.getByLabelText('Or PR description'), 'Update cursor handling');
    await user.click(screen.getByRole('button', { name: 'Check readiness' }));
    expect(await screen.findByText('Tests were not executed.')).toBeInTheDocument();
    expect(api.readiness).toHaveBeenCalledWith('', 'Update cursor handling');
  });

  it('updates and removes saved workspace entries', async () => {
    const entry = { id: 1, kind: 'plan', issue: ref, title: issue.title, source_url: issue.html_url,
      plan, progress: 'saved', created_at: '2026-01-01T00:00:00Z' };
    api.workspace.mockResolvedValue([entry]);
    api.progress.mockResolvedValue({ ...entry, progress: 'done' });
    api.remove.mockResolvedValue(undefined);
    vi.spyOn(window, 'confirm').mockReturnValue(true);
    const onPlan = vi.fn();
    const user = userEvent.setup();
    render(<MyWorkspace onPlan={onPlan} />);
    const card = (await screen.findByText(/#12 Cursor encoding/)).closest('li')!;
    await user.selectOptions(within(card).getByLabelText('Progress'), 'done');
    expect(api.progress).toHaveBeenCalledWith(1, 'done');
    await user.click(within(card).getByRole('button', { name: 'Open plan' }));
    expect(onPlan).toHaveBeenCalledWith(plan);
    await user.click(within(card).getByRole('button', { name: 'Remove' }));
    expect(await screen.findByText('No saved issues or plans yet.')).toBeInTheDocument();
  });
});
