import { useEffect, useMemo, useRef, useState } from 'react';
import type { KeyboardEvent, ReactNode } from 'react';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import { getIntelligence } from '../api/repositories';
import type { IntelligenceResources, RepositoryDocument } from '../types/intelligence';
import type { RepositoryOverview } from '../types/repository';

const tabs = [
  ['overview', 'Overview'], ['readme', 'README'], ['contribution-guide', 'Contribution Guide'],
  ['tree', 'File Explorer'], ['languages', 'Languages'], ['setup', 'Setup & Testing'],
] as const;
type Tab = typeof tabs[number][0];

function safeUrl(value: string, base?: string): string | undefined {
  try {
    const url = new URL(value, base);
    return (url.protocol === 'https:' || url.protocol === 'http:') && !url.username && !url.password
      ? url.href : undefined;
  } catch {
    return undefined;
  }
}

function SourceLink({ url, children }: { url: string; children: ReactNode }) {
  const href = safeUrl(url);
  return href ? <a className="intel-source" href={href} target="_blank" rel="noreferrer">{children} ↗</a> : null;
}

function Markdown({ content, source }: { content: string; source: string }) {
  return (
    <div className="intel-markdown">
      <ReactMarkdown
        skipHtml
        remarkPlugins={[remarkGfm]}
        components={{
          a: ({ href, children }) => {
            const url = href ? safeUrl(href, source) : undefined;
            return url ? <a href={url} target="_blank" rel="noreferrer">{children}</a> : <span>{children}</span>;
          },
          img: ({ alt }) => <span>{alt ? '[Image: ' + alt + ']' : '[Image]'}</span>,
        }}
      >{content}</ReactMarkdown>
    </div>
  );
}

function DocumentPanel({ document }: { document: RepositoryDocument }) {
  return (
    <article className="intel-document">
      <div className="intel-document__header">
        <strong>{document.path}</strong>
        <SourceLink url={document.source_url}>View source</SourceLink>
      </div>
      {document.content.trim() ? <Markdown content={document.content} source={document.source_url} />
        : <p className="intel-muted">This document is empty.</p>}
    </article>
  );
}

function ResourcePanel<K extends keyof IntelligenceResources>({
  resource, owner, repo, children,
}: {
  resource: K; owner: string; repo: string; children: (data: IntelligenceResources[K]) => ReactNode;
}) {
  const [attempt, setAttempt] = useState(0);
  const [result, setResult] = useState<
    { state: 'loading' } | { state: 'error'; message: string } | { state: 'ready'; data: IntelligenceResources[K] }
  >({ state: 'loading' });
  useEffect(() => {
    const controller = new AbortController();
    setResult({ state: 'loading' });
    getIntelligence(owner, repo, resource, controller.signal).then(
      data => { if (!controller.signal.aborted) setResult({ state: 'ready', data }); },
      error => {
        if (!controller.signal.aborted) setResult({
          state: 'error', message: error instanceof Error ? error.message : 'Request failed.',
        });
      },
    );
    return () => controller.abort();
  }, [owner, repo, resource, attempt]);
  if (result.state === 'loading') return <p role="status" className="intel-muted">Loading from GitHub…</p>;
  if (result.state === 'error') return (
    <div className="intel-error">
      <p role="alert">{result.message}</p>
      <button type="button" onClick={() => setAttempt(value => value + 1)}>Retry</button>
    </div>
  );
  const snapshotAt = 'snapshot_at' in result.data && typeof result.data.snapshot_at === 'string'
    ? result.data.snapshot_at : undefined;
  return <>
    {snapshotAt && <p role="status" className="intel-warning">
      Showing a saved GitHub snapshot from {new Date(snapshotAt).toLocaleString()}. Live refresh is unavailable.
    </p>}
    {children(result.data)}
  </>;
}

type Entry = IntelligenceResources['tree']['entries'][number];

function FileExplorer({ tree }: { tree: IntelligenceResources['tree'] }) {
  const [folder, setFolder] = useState('');
  const [expanded, setExpanded] = useState<Set<string>>(() => new Set());
  const byParent = useMemo(() => {
    const groups = new Map<string, Entry[]>();
    for (const entry of tree.entries) {
      const index = entry.path.lastIndexOf('/');
      const parent = index < 0 ? '' : entry.path.slice(0, index);
      const group = groups.get(parent) ?? [];
      group.push(entry);
      groups.set(parent, group);
    }
    for (const group of groups.values()) {
      group.sort((a, b) => a.type === b.type ? a.path.localeCompare(b.path) : a.type === 'tree' ? -1 : 1);
    }
    return groups;
  }, [tree.entries]);
  function toggle(path: string) {
    setExpanded(previous => {
      const next = new Set(previous);
      if (next.has(path)) next.delete(path);
      else next.add(path);
      return next;
    });
  }
  const parts = folder ? folder.split('/') : [];
  return (
    <div>
      <p className="intel-muted">Branch: {tree.branch}</p>
      {tree.truncated && <p className="intel-warning" role="status">GitHub truncated this tree. Some paths may be missing.</p>}
      <nav className="intel-breadcrumb" aria-label="File explorer path">
        <button type="button" onClick={() => setFolder('')}>Root</button>
        {parts.map((part, index) => (
          <span key={index}> / <button type="button" onClick={() => setFolder(parts.slice(0, index + 1).join('/'))}>{part}</button></span>
        ))}
      </nav>
      <FolderEntries key={folder} parent={folder} groups={byParent} expanded={expanded} toggle={toggle} open={setFolder} />
    </div>
  );
}

function FolderEntries({ parent, groups, expanded, toggle, open }: {
  parent: string; groups: Map<string, Entry[]>; expanded: Set<string>;
  toggle: (path: string) => void; open: (path: string) => void;
}) {
  const [limit, setLimit] = useState(200);
  const entries = groups.get(parent) ?? [];
  if (!entries.length) return <p className="intel-muted">No files are available in this directory.</p>;
  return (
    <>
      <ul className="intel-files">
        {entries.slice(0, limit).map(entry => {
          const name = entry.path.split('/').at(-1);
          const isFolder = entry.type === 'tree';
          const isExpanded = expanded.has(entry.path);
          return (
            <li key={entry.path}>
              <div className="intel-file-row">
                {isFolder ? <>
                  <button type="button" aria-label={(isExpanded ? 'Collapse ' : 'Expand ') + entry.path}
                    aria-expanded={isExpanded} onClick={() => toggle(entry.path)}>{isExpanded ? '−' : '+'}</button>
                  <button type="button" onClick={() => open(entry.path)}>{name}/</button>
                </> : <SourceLink url={entry.source_url}>{name}</SourceLink>}
              </div>
              {isFolder && isExpanded && <FolderEntries parent={entry.path} groups={groups}
                expanded={expanded} toggle={toggle} open={open} />}
            </li>
          );
        })}
      </ul>
      {entries.length > limit && <button type="button" onClick={() => setLimit(value => value + 200)}>Show more files</button>}
    </>
  );
}

export function RepositoryIntelligence({ repository, owner, repo }: {
  repository: RepositoryOverview | null; owner: string; repo: string;
}) {
  const [active, setActive] = useState<Tab>('overview');
  const tabRefs = useRef<Array<HTMLButtonElement | null>>([]);
  function onTabKey(event: KeyboardEvent<HTMLButtonElement>, index: number) {
    let next = index;
    if (event.key === 'ArrowRight') next = (index + 1) % tabs.length;
    else if (event.key === 'ArrowLeft') next = (index + tabs.length - 1) % tabs.length;
    else if (event.key === 'Home') next = 0;
    else if (event.key === 'End') next = tabs.length - 1;
    else return;
    event.preventDefault();
    setActive(tabs[next][0]);
    tabRefs.current[next]?.focus();
  }
  return (
    <section className="intel-section" aria-labelledby="intel-title">
      <div className="section-heading"><div><div className="eyebrow">GITHUB SOURCES</div>
        <h2 id="intel-title">Repository intelligence</h2></div></div>
      <div className="intel-panel">
        <div className="intel-tabs" role="tablist" aria-label="Repository intelligence">
          {tabs.map(([id, label], index) => (
            <button key={id} type="button" role="tab" id={'intel-tab-' + id}
              aria-selected={active === id} aria-controls="intel-content" tabIndex={active === id ? 0 : -1}
              ref={element => { tabRefs.current[index] = element; }}
              onKeyDown={event => onTabKey(event, index)} onClick={() => setActive(id)}>{label}</button>
          ))}
        </div>
        <div id="intel-content" role="tabpanel" aria-labelledby={'intel-tab-' + active} tabIndex={0} className="intel-content">
          {active === 'overview' && <>
            <h3>Repository sources</h3>
            <p className="intel-muted">Explore documentation, source files, languages, and setup instructions from GitHub.</p>
            {repository && <SourceLink url={repository.html_url}>Open {repository.full_name}</SourceLink>}
          </>}
          {active === 'readme' && <ResourcePanel resource="readme" owner={owner} repo={repo}>
            {data => data.document ? <DocumentPanel document={data.document} /> : <p className="intel-muted">No README was found.</p>}
          </ResourcePanel>}
          {active === 'contribution-guide' && <ResourcePanel resource="contribution-guide" owner={owner} repo={repo}>
            {data => <>
              {data.tree_truncated && <p className="intel-warning">The GitHub tree was truncated. Other guides may exist.</p>}
              {data.results_limited && <p className="intel-warning">Only the first five matching guides are shown.</p>}
              {data.guides.length ? data.guides.map(doc => <DocumentPanel key={doc.path} document={doc} />)
                : <p className="intel-muted">No contribution guide was found in the available repository tree.</p>}
            </>}
          </ResourcePanel>}
          {active === 'tree' && <ResourcePanel resource="tree" owner={owner} repo={repo}>
            {data => <FileExplorer tree={data} />}
          </ResourcePanel>}
          {active === 'languages' && <ResourcePanel resource="languages" owner={owner} repo={repo}>
            {data => data.languages.length ? <ul className="intel-languages">
              {data.languages.map(language => <li key={language.name}>
                <strong>{language.name}</strong><span>{language.bytes.toLocaleString()} bytes · {language.percentage}%</span>
              </li>)}
            </ul> : <p className="intel-muted">GitHub returned no language data.</p>}
          </ResourcePanel>}
          {active === 'setup' && <ResourcePanel resource="setup" owner={owner} repo={repo}>
            {data => <>
              {(data.discovery_limited || data.extraction_limited) &&
                <p className="intel-warning">Documentation discovery or extraction was limited.</p>}
              <p className="intel-muted">Sections copied from documented headings. Review the source before running commands.</p>
              {(['prerequisites', 'installation', 'build', 'tests'] as const).map(category => (
                <section key={category} className="intel-setup">
                  <h3>{{ prerequisites: 'Prerequisites', installation: 'Installation', build: 'Build', tests: 'Tests' }[category]}</h3>
                  {data.instructions.filter(item => item.category === category).map((item, index) => (
                    <div key={index}><SourceLink url={item.source_url}>{item.source_path}</SourceLink>
                      <Markdown content={item.text} source={item.source_url} /></div>
                  ))}
                  {!data.instructions.some(item => item.category === category) &&
                    <p className="intel-muted">Not documented in the extracted sections.</p>}
                </section>
              ))}
            </>}
          </ResourcePanel>}
        </div>
      </div>
    </section>
  );
}
