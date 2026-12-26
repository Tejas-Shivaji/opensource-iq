import { useEffect, useMemo, useState } from 'react';
import type { FormEvent, ReactNode } from 'react';
import { productApi } from '../api/repositories';
import type { ContributionPlan, ExploredIssue, IssueRef, PRReport, Progress, WorkspaceEntry } from '../types/product';

function message(error: unknown) {
  return error instanceof Error ? error.message : 'The request failed. Please retry.';
}

function Link({ href, children }: { href: string; children: ReactNode }) {
  let safe = false;
  try {
    const url = new URL(href);
    safe = url.protocol === 'https:' && url.hostname === 'github.com' && !url.username && !url.password;
  } catch { /* Ignore invalid source links. */ }
  return safe ? <a className="product-link" href={href} target="_blank" rel="noreferrer">{children} ↗</a> : <span>{children}</span>;
}

function Notice({ text, retry }: { text: string; retry?: () => void }) {
  return <div className="product-notice" role="status">{text} {retry && <button type="button" onClick={retry}>Retry</button>}</div>;
}

const suitabilityLabels = {
  explicit_label: 'Beginner label', appears_approachable: 'Approachability signals', unspecified: 'Unspecified',
};

export function SmartIssueExplorer({ owner, repo, onPlan, readOnly = false }: {
  owner: string; repo: string; onPlan: (issue: IssueRef) => void; readOnly?: boolean;
}) {
  const [state, setState] = useState<'open' | 'closed' | 'all'>('open');
  const [items, setItems] = useState<ExploredIssue[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [staleAt, setStaleAt] = useState<string | null>(null);
  const [notice, setNotice] = useState('');
  const [attempt, setAttempt] = useState(0);
  const [search, setSearch] = useState('');
  const [label, setLabel] = useState('');
  const [fit, setFit] = useState('all');
  const [sort, setSort] = useState('updated');
  const [visibleLimit, setVisibleLimit] = useState(20);
  useEffect(() => {
    const controller = new AbortController();
    setLoading(true); setError(''); setItems([]); setLabel(''); setStaleAt(null); setVisibleLimit(20);
    productApi.issues(owner, repo, state, controller.signal).then(
      data => { if (!controller.signal.aborted) { setItems(data.issues); setStaleAt(data.stale ? data.synced_at ?? 'unknown' : null); setLoading(false); } },
      err => { if (!controller.signal.aborted) { setError(message(err)); setLoading(false); } },
    );
    return () => controller.abort();
  }, [owner, repo, state, attempt]);
  const labels = useMemo(() => Array.from(new Set(items.flatMap(item => item.issue.labels.map(l => l.name)))).sort(), [items]);
  const visible = useMemo(() => items.filter(({ issue, suitability }) => {
    const text = (issue.title + ' ' + (issue.body ?? '')).toLowerCase();
    return text.includes(search.trim().toLowerCase()) && (!label || issue.labels.some(l => l.name === label))
      && (fit === 'all' || suitability.kind === fit);
  }).sort((a, b) => sort === 'comments' ? b.issue.comments - a.issue.comments
    : sort === 'newest' ? Date.parse(b.issue.created_at) - Date.parse(a.issue.created_at)
    : Date.parse(b.issue.updated_at) - Date.parse(a.issue.updated_at)), [items, search, label, fit, sort]);
  async function save(issue: IssueRef) {
    try { await productApi.save(issue); setNotice('Issue saved to My Workspace.'); }
    catch (err) { setNotice(message(err)); }
  }
  return <section className="product-panel">
    <h2>Issue Explorer</h2>
    <p className="intel-muted">Search the latest issues retrieved from GitHub. Pull requests are excluded. Signals are suggestions, not difficulty guarantees.</p>
    <div className="product-filters">
      <label>Search title and description<input type="search" value={search} onChange={e => setSearch(e.target.value)} /></label>
      <label>State<select value={state} onChange={e => setState(e.target.value as typeof state)}>
        <option value="open">Open</option><option value="closed">Closed</option><option value="all">All</option></select></label>
      <label>Label<select value={label} onChange={e => setLabel(e.target.value)}>
        <option value="">All labels</option>{labels.map(l => <option key={l}>{l}</option>)}</select></label>
      <label>Suitability<select value={fit} onChange={e => setFit(e.target.value)}>
        <option value="all">All signals</option>{Object.entries(suitabilityLabels).map(([key, value]) =>
          <option value={key} key={key}>{value}</option>)}</select></label>
      <label>Sort<select value={sort} onChange={e => setSort(e.target.value)}>
        <option value="updated">Recently updated</option><option value="newest">Newest</option><option value="comments">Most comments</option></select></label>
    </div>
    {notice && <Notice text={notice} />}
    {loading && <Notice text="Loading GitHub issues…" />}
    {error && <Notice text={error} retry={() => setAttempt(v => v + 1)} />}
    {staleAt && <Notice text={'Showing a saved snapshot from ' + (staleAt === 'unknown' ? 'an unknown time' : new Date(staleAt).toLocaleString()) + '. GitHub is currently unavailable. Saved snapshots may omit descriptions.'}
      retry={() => setAttempt(v => v + 1)} />}
    {!loading && !error && <>
      <p className="intel-muted">Showing {Math.min(visibleLimit, visible.length)} of {visible.length} matching issues from {items.length} retrieved. Search applies to this loaded set.</p>
      {!visible.length && <Notice text="No issues match these filters." />}
      <ul className="product-list">{visible.slice(0, visibleLimit).map(({ issue, suitability }) => {
        const ref = { owner, repo, number: issue.number };
        return <li key={issue.number} className="product-card">
          <h3><Link href={issue.html_url}>#{issue.number} {issue.title}</Link></h3>
          <p className="intel-muted">{issue.state} · {issue.comments} comments · Updated {new Date(issue.updated_at).toLocaleDateString()}</p>
          <div className="product-tags">{issue.labels.map(l => <span key={l.name}>{l.name}</span>)}</div>
          <strong>{suitabilityLabels[suitability.kind]}</strong>
          <ul>{suitability.reasons.map(reason => <li key={reason}>{reason}</li>)}</ul>
          {!readOnly && <div className="product-actions">
            <button type="button" onClick={() => onPlan(ref)}>Plan contribution</button>
            <button type="button" onClick={() => void save(ref)}>Save issue</button>
          </div>}
        </li>;
      })}</ul>
      {visible.length > visibleLimit && <button type="button" onClick={() => setVisibleLimit(v => v + 20)}>Show more issues</button>}
    </>}
  </section>;
}

function PlanContent({ plan }: { plan: ContributionPlan }) {
  const sections = [
    ['Technical concepts', plan.draft.concepts], ['Implementation steps', plan.draft.steps],
    ['Testing recommendations', plan.draft.tests], ['Potential risks', plan.draft.risks],
    ['Questions to clarify', plan.draft.questions],
  ] as const;
  return <article className="product-card">
    <h3><Link href={plan.issue_url}>#{plan.issue.number} {plan.issue_title}</Link></h3>
    <h3>AI summary and explanation</h3><p><strong>Summary</strong> {plan.draft.summary}</p><p>{plan.draft.explanation}</p>
    <h3>Verified source excerpts</h3>
    {plan.evidence.length ? plan.evidence.map(e => <details key={e.id}>
      <summary>{e.id} · <Link href={e.source_url}>{e.path}</Link></summary>
      {e.reason && <p>AI relevance hypothesis · {e.reason}</p>}<pre>{e.excerpt}</pre>
    </details>) : <p className="intel-muted">No matching source excerpts were selected.</p>}
    <p className="intel-muted">{plan.context_note}</p>
    <h3>AI suggestions</h3>
    {sections.map(([title, values]) => <section key={title}><h4>{title}</h4>
      {values.length ? <ol>{values.map((v, i) => <li key={i}>{v}</li>)}</ol> : <p className="intel-muted">No suggestions returned.</p>}
    </section>)}
  </article>;
}

export function ContributionPlanner({ owner, repo, selected, initialPlan }: {
  owner: string; repo: string; selected: IssueRef | null; initialPlan: ContributionPlan | null;
}) {
  const [number, setNumber] = useState(String(selected?.number ?? initialPlan?.issue.number ?? ''));
  const [plan, setPlan] = useState<ContributionPlan | null>(initialPlan);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState('');
  const ref = selected ?? initialPlan?.issue ?? { owner, repo, number: 0 };
  async function generate(event: FormEvent) {
    event.preventDefault(); setBusy(true); setNotice(''); setPlan(null);
    try { setPlan(await productApi.plan({ ...ref, number: Number(number) })); }
    catch (err) { setNotice(message(err)); } finally { setBusy(false); }
  }
  async function save() {
    if (!plan) return;
    try { await productApi.save(plan.issue, plan); setNotice('Plan saved to My Workspace.'); }
    catch (err) { setNotice(message(err)); }
  }
  return <section className="product-panel"><h2>Contribution Planner</h2>
    <p className="intel-muted">Generate a Gemini plan from a real issue and retrieved source excerpts. Suggestions require contributor review.</p>
    <form className="product-form" onSubmit={generate}>
      <p>{ref.owner}/{ref.repo}</p>
      <label>GitHub issue number<input type="number" min="1" max="2147483647" required value={number} onChange={e => setNumber(e.target.value)} /></label>
      <button disabled={busy} type="submit">{busy ? 'Generating…' : 'Generate plan'}</button>
    </form>
    {notice && <Notice text={notice} />}
    {plan && <><PlanContent plan={plan} /><button type="button" onClick={() => void save()}>Save plan</button></>}
  </section>;
}

export function PRReadiness() {
  const [url, setUrl] = useState('');
  const [description, setDescription] = useState('');
  const [report, setReport] = useState<PRReport | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  async function check(event: FormEvent) {
    event.preventDefault(); setBusy(true); setError(''); setReport(null);
    try { setReport(await productApi.readiness(url, description)); }
    catch (err) { setError(message(err)); } finally { setBusy(false); }
  }
  return <section className="product-panel"><h2>PR Readiness</h2>
    <p className="intel-muted">Check public PR metadata or review a description. This does not execute tests or approve changes.</p>
    <form className="product-form" onSubmit={check}>
      <label>Public GitHub PR URL<input type="url" maxLength={300} value={url} onChange={e => setUrl(e.target.value)} placeholder="https://github.com/owner/repo/pull/123" /></label>
      <label>Or PR description<textarea maxLength={12000} rows={5} value={description} onChange={e => setDescription(e.target.value)} /></label>
      <button type="submit" disabled={busy || (!url.trim() && !description.trim())}>{busy ? 'Checking…' : 'Check readiness'}</button>
    </form>
    {error && <Notice text={error} />}
    {report && <article className="product-card"><h3>{report.title ?? 'Description review'}</h3>
      {report.source_url && <Link href={report.source_url}>View pull request</Link>}
      {!!report.linked_issues.length && <p>Linked issue references · {report.linked_issues.map(n => '#' + n).join(', ')}</p>}
      {!!report.changed_files?.length && <details><summary>Changed files ({report.changed_files.length})</summary>
        <ul>{report.changed_files.map(path => <li key={path}>{path}</li>)}</ul></details>}
      <ul>{report.checks.map(c => <li key={c.name}><strong>{c.name} · {c.status}</strong><p>{c.explanation}</p></li>)}</ul>
      <h3>Suggested improvements</h3>{report.suggestions.length ? <ul>{report.suggestions.map(s => <li key={s}>{s}</li>)}</ul> : <p>No missing items detected by these checks.</p>}
      {report.limitations.map(l => <p className="intel-muted" key={l}>{l}</p>)}
    </article>}
  </section>;
}

export function MyWorkspace({ onPlan }: { onPlan: (plan: ContributionPlan) => void }) {
  const [entries, setEntries] = useState<WorkspaceEntry[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    setLoading(true); setError('');
    productApi.workspace(controller.signal).then(
      data => { if (!controller.signal.aborted) { setEntries(data); setLoading(false); } },
      err => { if (!controller.signal.aborted) { setError(message(err)); setLoading(false); } },
    );
    return () => controller.abort();
  }, [attempt]);
  async function update(id: number, progress: Progress) {
    try { const entry = await productApi.progress(id, progress); setEntries(old => old.map(e => e.id === id ? entry : e)); }
    catch (err) { setError(message(err)); }
  }
  async function remove(id: number) {
    if (!window.confirm('Remove this saved entry?')) return;
    try { await productApi.remove(id); setEntries(old => old.filter(e => e.id !== id)); }
    catch (err) { setError(message(err)); }
  }
  return <section className="product-panel"><h2>My Workspace</h2>
    <p className="intel-muted">Saved locally in the server's single-user SQLite workspace.</p>
    {loading && <Notice text="Loading saved work…" />}
    {error && <Notice text={error} retry={() => setAttempt(v => v + 1)} />}
    {!loading && !error && !entries.length && <Notice text="No saved issues or plans yet." />}
    <ul className="product-list">{entries.map(entry => <li className="product-card" key={entry.id}>
      <h3><Link href={entry.source_url}>#{entry.issue.number} {entry.title}</Link></h3>
      <p className="intel-muted">{entry.issue.owner}/{entry.issue.repo} · {entry.kind}</p>
      <div className="product-actions"><label>Progress <select value={entry.progress} onChange={e => void update(entry.id, e.target.value as Progress)}>
        <option value="saved">Saved</option><option value="in_progress">In progress</option><option value="done">Done</option>
      </select></label>
        {entry.plan && <button type="button" onClick={() => onPlan(entry.plan!)}>Open plan</button>}
        <button type="button" onClick={() => void remove(entry.id)}>Remove</button>
      </div>
    </li>)}</ul>
  </section>;
}
