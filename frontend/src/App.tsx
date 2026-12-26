import { useEffect, useState } from 'react';
import type { ReactNode } from 'react';
import { getRepositoryIssues, getRepositoryOverview } from './api/repositories';
import type { IssueSnapshot, RepositoryIssue, RepositoryOverview } from './types/repository';
import { RepositoryIntelligence } from './components/RepositoryIntelligence';
import { ContributionPlanner, MyWorkspace, PRReadiness, SmartIssueExplorer } from './components/ProductPages';
import type { ContributionPlan, IssueRef } from './types/product';

type IconName = 'grid' | 'chevron' | 'external' | 'spark' | 'database' | 'git';
type LoadState = 'loading' | 'loaded' | 'error';

function Icon({ name, size = 18 }: { name: IconName; size?: number }) {
  const common = {
    width: size,
    height: size,
    viewBox: '0 0 24 24',
    fill: 'none',
    stroke: 'currentColor',
    strokeWidth: 1.7,
    strokeLinecap: 'round' as const,
    strokeLinejoin: 'round' as const,
    'aria-hidden': true as const,
  };

  switch (name) {
    case 'grid':
      return <svg {...common}><rect x="3.5" y="3.5" width="7" height="7" rx="1.7" /><rect x="13.5" y="3.5" width="7" height="7" rx="1.7" /><rect x="3.5" y="13.5" width="7" height="7" rx="1.7" /><rect x="13.5" y="13.5" width="7" height="7" rx="1.7" /></svg>;
    case 'chevron':
      return <svg {...common}><path d="m9 18 6-6-6-6" /></svg>;
    case 'external':
      return <svg {...common}><path d="M14 4h6v6" /><path d="m20 4-9 9" /><path d="M18 13v5a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h5" /></svg>;
    case 'spark':
      return <svg {...common}><path d="m12 3 1.8 5.2L19 10l-5.2 1.8L12 17l-1.8-5.2L5 10l5.2-1.8L12 3Z" /><path d="m19 15 .8 2.2L22 18l-2.2.8L19 21l-.8-2.2L16 18l2.2-.8L19 15Z" /></svg>;
    case 'database':
      return <svg {...common}><ellipse cx="12" cy="5" rx="8" ry="3" /><path d="M4 5v14c0 1.7 3.6 3 8 3s8-1.3 8-3V5" /><path d="M4 12c0 1.7 3.6 3 8 3s8-1.3 8-3" /></svg>;
    case 'git':
      return <svg {...common}><circle cx="6" cy="6" r="2.25" /><circle cx="18" cy="18" r="2.25" /><circle cx="18" cy="6" r="2.25" /><path d="M8.25 6H12a6 6 0 0 1 6 6v3.75M6 8.25v7.5A2.25 2.25 0 0 0 8.25 18H15.75" /></svg>;
  }
}

function BrandMark() {
  return (
    <div className="brand-mark" aria-hidden="true">
      <span className="brand-mark__top" />
      <span className="brand-mark__bottom" />
    </div>
  );
}

const pages = [
  ['overview', 'Overview'], ['intelligence', 'Repository Intelligence'], ['issues', 'Issue Explorer'],
  ['planner', 'Contribution Planner'], ['readiness', 'PR Readiness'], ['workspace', 'My Workspace'],
] as const;
const publicDemo = import.meta.env.VITE_PUBLIC_DEMO_MODE === '1';
type Page = typeof pages[number][0];

function currentPage(): Page {
  const hash = window.location.hash.slice(1);
  return pages.find(([id]) => id === hash)?.[0] ?? 'overview';
}

function Sidebar({ state, page, navigate, snapshotAt }: { state: LoadState; page: Page; navigate: (page: Page) => void; snapshotAt?: string }) {
  const note = {
    loading: 'Fetching current repository metadata.',
    loaded: snapshotAt ? 'Showing saved GitHub metadata.' : 'Live metadata from the GitHub REST API.',
    error: 'Repository data could not be loaded.',
  }[state];

  return (
    <aside className="sidebar" aria-label="Primary">
      <a className="brand" href="#overview" onClick={() => navigate('overview')} aria-label="OpenSource IQ home">
        <BrandMark />
        <span className="brand__copy">
          <span className="brand__name">OpenSource <b>IQ</b></span>
          <span className="brand__caption">CONTRIBUTION INTELLIGENCE</span>
        </span>
      </a>

      <div className="sidebar__section-label">WORKSPACE</div>
      <nav className="sidebar__nav" aria-label="Workspace">
        {pages.map(([id, label]) => <a key={id} className={'nav-item' + (page === id ? ' nav-item--active' : '')}
          href={'#' + id} onClick={() => navigate(id)} aria-current={page === id ? 'page' : undefined}>
          <Icon name={id === 'overview' ? 'grid' : id === 'intelligence' ? 'database' : id === 'planner' ? 'spark' : 'git'} size={17} />
          <span>{label}</span>
        </a>)}
      </nav>

      <div className="sidebar__bottom">
        <div className="sidebar-note">
          <span className="sidebar-note__icon"><Icon name="spark" size={15} /></span>
          <div>
            <div className="sidebar-note__title">Repository overview</div>
            <div className="sidebar-note__body">{note}</div>
          </div>
        </div>
        <div className="sidebar__footer">
          <span className="status-dot" />
          <span>OpenSource IQ</span>
          <span className="sidebar__version">MVP</span>
        </div>
      </div>
    </aside>
  );
}

function StatCard({
  label,
  icon,
  value,
  state,
  snapshotAt,
}: {
  label: string;
  icon: IconName;
  value: number | null;
  state: LoadState;
  snapshotAt?: string;
}) {
  const displayValue = value === null ? '—' : new Intl.NumberFormat().format(value);
  const accessibleValue = value === null ? (state === 'loading' ? 'loading' : 'unavailable') : displayValue;
  const hint = {
    loading: 'Fetching from GitHub',
    loaded: snapshotAt ? 'Saved GitHub snapshot' : 'Live from GitHub',
    error: 'Unavailable',
  }[state];

  return (
    <article className="stat-card" aria-label={`${label}: ${accessibleValue}`}>
      <div className="stat-card__top">
        <span className="stat-card__label">{label}</span>
        <span className="stat-card__icon"><Icon name={icon} size={16} /></span>
      </div>
      <div className="stat-card__value" aria-hidden="true">{displayValue}</div>
      <div className={`stat-card__hint${state === 'error' ? ' stat-card__hint--error' : ''}`}>
        <span className="quiet-dot" />{hint}
      </div>
    </article>
  );
}

function SectionHeading({
  eyebrow,
  title,
  titleId,
  children,
}: {
  eyebrow: string;
  title: string;
  titleId?: string;
  children?: ReactNode;
}) {
  return (
    <div className="section-heading">
      <div>
        <div className="eyebrow">{eyebrow}</div>
        <h2 id={titleId}>{title}</h2>
      </div>
      {children}
    </div>
  );
}

function formatDate(value: string): string {
  return new Intl.DateTimeFormat(undefined, { year: 'numeric', month: 'short', day: 'numeric' }).format(new Date(value));
}

function formatDateTime(value: string): string {
  return new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeStyle: 'short' }).format(new Date(value));
}

function IssueRow({ issue }: { issue: RepositoryIssue }) {
  return (
    <li className="issue-row">
      <div className="issue-row__content">
        <div className="issue-row__heading">
          <a href={issue.html_url} target="_blank" rel="noreferrer">
            <span className="issue-row__number">#{issue.number}</span>{' '}{issue.title}
            <Icon name="external" size={13} />
          </a>
        </div>
        <div className="issue-row__labels">
          {issue.labels.length > 0
            ? issue.labels.map((label) => <span className="issue-label" key={label.name}>{label.name}</span>)
            : <span className="issue-label-empty">No labels</span>}
        </div>
      </div>
      <div className="issue-row__meta">
        <span>{issue.comments} {issue.comments === 1 ? 'comment' : 'comments'}</span>
        <time dateTime={issue.updated_at}>Updated {formatDate(issue.updated_at)}</time>
      </div>
    </li>
  );
}

function IssueExplorer({
  state,
  snapshot,
  error,
}: {
  state: LoadState;
  snapshot: IssueSnapshot | null;
  error: string | null;
}) {
  const [searchTerm, setSearchTerm] = useState('');
  const [selectedLabel, setSelectedLabel] = useState('');
  const issues = snapshot?.issues ?? [];
  const availableLabels = Array.from(new Set(issues.flatMap((issue) => issue.labels.map((label) => label.name))))
    .sort((left, right) => left.localeCompare(right));
  const normalizedSearch = searchTerm.trim().toLocaleLowerCase();
  const visibleIssues = issues.filter((issue) => {
    const searchText = `${issue.title} ${issue.labels.map((label) => label.name).join(' ')}`.toLocaleLowerCase();
    return searchText.includes(normalizedSearch)
      && (!selectedLabel || issue.labels.some((label) => label.name === selectedLabel));
  });

  return (
    <section className="issues-section" aria-labelledby="issues-title">
      <SectionHeading eyebrow="CONTRIBUTION OPPORTUNITIES" title="Open issues" titleId="issues-title">
        <span className="issues-total">
          {snapshot ? `${snapshot.issues.length} loaded` : state === 'loading' ? 'Loading' : 'Unavailable'}
        </span>
      </SectionHeading>
      <div className="issues-panel">
        <div className="issues-toolbar">
          <label className="issue-filter">
            <span>Search titles and labels</span>
            <input
              type="search"
              value={searchTerm}
              onChange={(event) => setSearchTerm(event.target.value)}
              placeholder="Search open issues"
              disabled={!snapshot}
            />
          </label>
          <label className="issue-filter issue-filter--label">
            <span>Label</span>
            <select value={selectedLabel} onChange={(event) => setSelectedLabel(event.target.value)} disabled={!snapshot}>
              <option value="">All labels</option>
              {availableLabels.map((label) => <option key={label} value={label}>{label}</option>)}
            </select>
          </label>
        </div>

        {snapshot?.stale && (
          <p className="issues-stale" role="status">
            Showing the last saved snapshot from {formatDateTime(snapshot.synced_at)}. Live refresh is unavailable.
          </p>
        )}
        {state === 'loading' && <p className="issues-message" role="status">Loading open issues from GitHub…</p>}
        {state === 'error' && <p className="issues-message issues-message--error" role="alert">{error}</p>}
        {state === 'loaded' && snapshot?.issues.length === 0 && (
          <p className="issues-message">GitHub returned no open issues for this repository.</p>
        )}
        {state === 'loaded' && snapshot && snapshot.issues.length > 0 && visibleIssues.length === 0 && (
          <p className="issues-message">No open issues match these filters.</p>
        )}
        {state === 'loaded' && snapshot && visibleIssues.length > 0 && (
          <>
            <div className="issues-result-count">Showing {visibleIssues.length} of {snapshot.issues.length} loaded issues</div>
            <ul className="issue-list" aria-label="Open issues">
              {visibleIssues.map((issue) => <IssueRow key={issue.number} issue={issue} />)}
            </ul>
          </>
        )}
      </div>
    </section>
  );
}

function RepositoryPicker({ owner, repo, onChange }: {
  owner: string; repo: string; onChange: (owner: string, repo: string) => void;
}) {
  const [value, setValue] = useState(owner + '/' + repo);
  return <form className="repository-picker" onSubmit={event => {
    event.preventDefault();
    const parts = value.trim().split('/');
    if (parts.length === 2 && parts.every(part => /^[A-Za-z0-9_][A-Za-z0-9_.-]{0,99}$/.test(part))) {
      onChange(parts[0], parts[1]);
    }
  }}>
    <label>Public GitHub repository<input required value={value} onChange={e => setValue(e.target.value)}
      pattern="[A-Za-z0-9_][A-Za-z0-9_.-]{0,99}/[A-Za-z0-9_][A-Za-z0-9_.-]{0,99}" placeholder="owner/repository" /></label>
    <button type="submit">Open repository</button>
  </form>;
}

function App() {
  const [page, setPage] = useState<Page>(currentPage);
  const [target, setTarget] = useState({ owner: 'datazip-inc', repo: 'olake-go' });
  const [selected, setSelected] = useState<IssueRef | null>(null);
  const [savedPlan, setSavedPlan] = useState<ContributionPlan | null>(null);
  const [repository, setRepository] = useState<RepositoryOverview | null>(null);
  const [state, setState] = useState<LoadState>('loading');
  const [error, setError] = useState<string | null>(null);
  const [issueSnapshot, setIssueSnapshot] = useState<IssueSnapshot | null>(null);
  const [issuesState, setIssuesState] = useState<LoadState>('loading');
  const [issuesError, setIssuesError] = useState<string | null>(null);

  useEffect(() => {
    const onHash = () => setPage(currentPage());
    window.addEventListener('hashchange', onHash);
    return () => window.removeEventListener('hashchange', onHash);
  }, []);

  function navigate(next: Page) {
    setPage(next);
    if (window.location.hash !== '#' + next) window.location.hash = next;
  }
  function openPlanner(issue: IssueRef) {
    setSelected(issue); setSavedPlan(null); navigate('planner');
  }
  function openPlan(plan: ContributionPlan) {
    setSelected(plan.issue); setSavedPlan(plan); navigate('planner');
  }

  useEffect(() => {
    const controller = new AbortController();
    setState('loading'); setIssuesState('loading'); setError(null); setIssuesError(null);
    setRepository(null); setIssueSnapshot(null);

    async function loadRepository() {
      try {
        const result = await getRepositoryOverview(target.owner, target.repo, controller.signal);
        if (controller.signal.aborted) return;
        setRepository(result);
        setState('loaded');
      } catch (loadError) {
        if (controller.signal.aborted) return;
        setRepository(null);
        setError(loadError instanceof Error ? loadError.message : 'Repository data could not be loaded.');
        setState('error');
      }
    }

    async function loadIssues() {
      try {
        const result = await getRepositoryIssues(target.owner, target.repo, controller.signal);
        if (controller.signal.aborted) return;
        setIssueSnapshot(result);
        setIssuesState('loaded');
      } catch (loadError) {
        if (controller.signal.aborted) return;
        setIssueSnapshot(null);
        setIssuesError(loadError instanceof Error ? loadError.message : 'Open issues could not be loaded.');
        setIssuesState('error');
      }
    }

    void loadRepository();
    void loadIssues();
    return () => controller.abort();
  }, [target]);

  const stateLabel = {
    loading: 'Loading GitHub',
    loaded: repository?.snapshot_at ? 'Saved GitHub snapshot' : 'GitHub data live',
    error: 'GitHub unavailable',
  }[state];

  return (
    <div className="app-shell" id="overview">
      <Sidebar state={state} page={page} navigate={navigate} snapshotAt={repository?.snapshot_at} />
      <main className="main-content">
        <header className="topbar">
          <div className="breadcrumbs" aria-label="Breadcrumb">
            <span>Workspace</span>
            <Icon name="chevron" size={14} />
            <span className="breadcrumbs__current">{pages.find(([id]) => id === page)?.[1]}</span>
          </div>
          <div className="topbar__right">
            <span className="topbar__environment"><span className="status-dot" />{stateLabel}</span>
            <div className="topbar__avatar" aria-label="OpenSource IQ">O</div>
          </div>
        </header>

        <div className="page-content">
          {publicDemo && <p className="product-notice" role="status">Public demo · Gemini planning and the shared workspace are disabled. Run locally for the full experience.</p>}
          {page === 'overview' && <>
          <section className="page-intro">
            <div>
              <div className="page-intro__kicker">YOUR CONTRIBUTION WORKSPACE</div>
              <h1>Overview</h1>
              <p>A clear starting point for understanding an open source project.</p>
            </div>
            <div className={`intro-badge intro-badge--${state}`}>
              <span className="intro-badge__spark"><Icon name="spark" size={15} /></span>
              {state === 'loaded' ? (repository?.snapshot_at ? 'Saved snapshot' : 'Live snapshot') : state === 'loading' ? 'Connecting' : 'Data unavailable'}
            </div>
          </section>

          <RepositoryPicker key={target.owner + '/' + target.repo} {...target} onChange={(owner, repo) => {
            setTarget({ owner, repo }); setSelected(null); setSavedPlan(null);
          }} />

          <section className="repository-card" aria-labelledby="repository-title">
            <div className="repository-card__main">
              <div className="repository-card__icon"><Icon name="git" size={20} /></div>
              <div className="repository-card__identity">
                <div className="repository-card__eyebrow">ACTIVE REPOSITORY</div>
                <h2 id="repository-title"><span>{target.owner}</span><i>/</i><strong>{target.repo}</strong></h2>
                <p>
                  {repository?.description ?? (state === 'loaded'
                    ? 'No description provided by GitHub.'
                    : state === 'error'
                      ? 'Repository details are currently unavailable.'
                      : 'Loading repository details from GitHub…')}
                </p>
              </div>
            </div>
            <a className="repository-link" href={'https://github.com/' + target.owner + '/' + target.repo} target="_blank" rel="noreferrer">
              View repository <Icon name="external" size={15} />
            </a>
          </section>

          <section className="stats-section" aria-labelledby="signals-title">
            <SectionHeading eyebrow="REPOSITORY SIGNALS" title="At a glance" titleId="signals-title">
              <span className={`pending-label pending-label--${state}`}>
                <span className="pending-label__dot" />
                {state === 'loaded' ? (repository?.snapshot_at ? 'Saved repository data' : 'Live repository data') : state === 'loading' ? 'Loading data' : 'Data unavailable'}
              </span>
            </SectionHeading>
            <div className="stats-grid" aria-busy={state === 'loading'}>
              <StatCard label="Stars" icon="spark" value={repository?.stargazers_count ?? null} state={state} snapshotAt={repository?.snapshot_at} />
              <StatCard label="Issues + PRs" icon="database" value={repository?.open_issues_count ?? null} state={state} snapshotAt={repository?.snapshot_at} />
              <StatCard label="Forks" icon="git" value={repository?.forks_count ?? null} state={state} snapshotAt={repository?.snapshot_at} />
            </div>
          </section>

          <section className="snapshot-section" aria-labelledby="snapshot-title">
            <SectionHeading eyebrow="PROJECT SNAPSHOT" title="Repository overview" />
            <div className="snapshot-panel">
              <div className="snapshot-panel__content">
                <div className="snapshot-panel__icon"><Icon name="database" size={19} /></div>
                <div className="snapshot-panel__body">
                  <h3 id="snapshot-title">
                    {state === 'loaded' ? (repository?.snapshot_at ? 'Saved repository snapshot' : 'Live repository snapshot') : state === 'loading' ? 'Loading repository snapshot' : 'Repository data unavailable'}
                  </h3>
                  <p
                    className={state === 'error' ? 'snapshot-panel__message snapshot-panel__message--error' : 'snapshot-panel__message'}
                    role={state === 'error' ? 'alert' : 'status'}
                  >
                    {state === 'loaded'
                      ? (repository?.snapshot_at
                        ? 'GitHub rate limits prevented a live refresh. Showing data captured ' + formatDateTime(repository.snapshot_at) + '.'
                        : 'Repository details below are returned by GitHub and refreshed when this page loads.')
                      : state === 'loading'
                        ? 'Requesting current metadata from GitHub…'
                        : error}
                  </p>
                  {repository && (
                    <dl className="repository-facts">
                      <div className="repository-fact">
                        <dt>Primary language</dt>
                        <dd>{repository.language ?? 'Not specified by GitHub'}</dd>
                      </div>
                      <div className="repository-fact">
                        <dt>Default branch</dt>
                        <dd>{repository.default_branch}</dd>
                      </div>
                      <div className="repository-fact">
                        <dt>Last updated</dt>
                        <dd>{formatDate(repository.updated_at)}</dd>
                      </div>
                    </dl>
                  )}
                </div>
              </div>
              <div className="snapshot-panel__footer">
                <span><span className="quiet-dot" />Source: GitHub REST API</span>
                <span className="snapshot-panel__state">
                  {state === 'loaded' ? (repository?.snapshot_at ? 'Saved' : 'Live') : state === 'loading' ? 'Loading' : 'Unavailable'}
                </span>
              </div>
            </div>
          </section>

          <RepositoryIntelligence repository={repository} {...target} />
          <IssueExplorer state={issuesState} snapshot={issueSnapshot} error={issuesError} />
          </>}
          {page === 'intelligence' && <>
            <h1>Repository Intelligence</h1><RepositoryIntelligence repository={repository} {...target} />
          </>}
          {page === 'issues' && <SmartIssueExplorer {...target} onPlan={openPlanner} readOnly={publicDemo} />}
          {page === 'planner' && publicDemo && <p className="product-notice">Contribution planning is disabled in the public demo.</p>}
          {page === 'planner' && !publicDemo && <ContributionPlanner key={(selected?.owner ?? target.owner) + '/' + (selected?.repo ?? target.repo) + '/' + (selected?.number ?? '')}
            {...target} selected={selected} initialPlan={savedPlan} />}
          {page === 'readiness' && <PRReadiness />}
          {page === 'workspace' && (publicDemo ? <p className="product-notice">The workspace is disabled in the public demo.</p> : <MyWorkspace onPlan={openPlan} />)}

          <footer className="page-footer">
            <span>OpenSource IQ</span>
            <span>Built for open source contributors</span>
          </footer>
        </div>
      </main>
    </div>
  );
}

export default App;
