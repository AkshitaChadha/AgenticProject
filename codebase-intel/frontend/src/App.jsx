import { useEffect, useState } from 'react';

const MAX_UPLOAD_BYTES = 10 * 1024 * 1024;
const UPLOAD_TTL_MS = 3 * 60 * 60 * 1000;
const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000').replace(/\/+$/, '');

function formatTimeRemaining(expiresAt, now) {
  if (!expiresAt) return '—';
  const minutes = Math.max(0, Math.ceil((expiresAt - now) / 60_000));
  if (!minutes) return 'Expiring';
  return `~${Math.floor(minutes / 60)}h ${String(minutes % 60).padStart(2, '0')}m`;
}

function formatBytes(bytes) {
  if (bytes < 1024 * 1024) return `${Math.max(1, Math.round(bytes / 1024))} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

function FileTree({ nodes, onSelectFile, selectedPath }) {
  if (!nodes?.length) {
    return <p className="muted tree-empty">No supported text files were found in this ZIP.</p>;
  }

  return (
    <ul className="tree-list">
      {nodes.map((node) => (
        <li key={`${node.kind}:${node.path}`}>
          {node.kind === 'directory' ? (
            <details className="tree-directory" open>
              <summary><span aria-hidden="true">▾</span>{node.name}</summary>
              <FileTree nodes={node.children} onSelectFile={onSelectFile} selectedPath={selectedPath} />
            </details>
          ) : (
            <button
              className={`tree-file${selectedPath === node.path ? ' selected' : ''}`}
              type="button"
              title={node.path}
              data-explorer-path={node.path}
              aria-pressed={selectedPath === node.path}
              onClick={() => onSelectFile?.(node.path)}
            >
              <span className="file-mark" aria-hidden="true">
                {node.path.toLowerCase().endsWith('.py') || node.path.toLowerCase().endsWith('.pyi') ? 'PY' : '·'}
              </span>
              <span>{node.name}</span>
              <code>{node.path}</code>
            </button>
          )}
        </li>
      ))}
    </ul>
  );
}

const NAV_ITEMS = [
  ['workspace', 'Overview', 'M3 4h7v7H3z M14 4h7v5h-7z M14 12h7v8h-7z M3 14h7v6H3z'],
  ['analysis', 'Analysis', 'M5 3h14v18H5z M8 8h8 M8 12h8 M8 16h5'],
  ['dependencies', 'Dependencies', 'M7 7h4v4H7z M15 15h4v4h-4z M11 9h4v8 M9 11v5h6'],
  ['architecture', 'Architecture', 'M4 5h6v5H4z M14 4h6v5h-6z M9 15h6v5H9z M10 8h4 M12 9v6'],
  ['search', 'Symbol search', 'M10.5 4a6.5 6.5 0 1 0 0 13 6.5 6.5 0 0 0 0-13z M16 16l4 4'],
  ['qa', 'Repository Q&A', 'M4 5h16v12H9l-5 4z M8 9h8 M8 13h5'],
  ['plan', 'Change plan', 'M7 4h10v17H5V6h2 M9 4h6v3H9z M8 11h6 M8 15h6'],
  ['tests', 'Generated tests', 'M5 4h14v17H5z M8 9l2 2 4-4 M8 15h8'],
];

function PageIcon({ path }) {
  return <svg viewBox="0 0 24 24" aria-hidden="true" focusable="false"><path d={path} /></svg>;
}

function AppSidebar({ activePage, collapsed, mobileOpen, onNavigate, onToggleCollapse, onCloseMobile, localMode }) {
  return (
    <>
      {mobileOpen && <button type="button" className="sidebar-backdrop" aria-label="Close navigation" onClick={onCloseMobile} />}
      <aside className={`app-sidebar${collapsed ? ' is-collapsed' : ''}${mobileOpen ? ' is-open' : ''}`} aria-label="App navigation">
        <div className="sidebar-heading">
          <span className="sidebar-mark" aria-hidden="true">CI</span>
          <span className="sidebar-title">Repository</span>
          <button type="button" className="sidebar-close" aria-label="Close navigation" onClick={onCloseMobile}>×</button>
        </div>
        <nav className="sidebar-nav" aria-label="Repository pages">
          {NAV_ITEMS.map(([page, label, path]) => {
            return (
              <button
                key={page}
                className={`sidebar-link${activePage === page ? ' is-active' : ''}`}
                type="button"
                aria-current={activePage === page ? 'page' : undefined}
                title={label}
                onClick={() => onNavigate(page)}
              >
                <PageIcon path={path} />
                <span>{label}{localMode && ['plan', 'tests'].includes(page) && <em className="coming-soon-badge">Coming soon</em>}</span>
              </button>
            );
          })}
        </nav>
        <button type="button" className="sidebar-collapse" onClick={onToggleCollapse} aria-label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}>
          <span aria-hidden="true">{collapsed ? '›' : '‹'}</span><span className="collapse-label">Collapse</span>
        </button>
        {localMode && <p className="local-privacy-note">Local mode: nothing leaves this computer.</p>}
      </aside>
    </>
  );
}

function SymbolList({ title, symbols }) {
  if (!symbols.length) return null;
  return (
    <div className="symbol-group">
      <h4>{title}</h4>
      <ul>
        {symbols.map((symbol) => (
          <li key={`${symbol.name}:${symbol.line}`}>
            <span>{symbol.name}</span>
            <code>line {symbol.line}</code>
          </li>
        ))}
      </ul>
    </div>
  );
}

function AnalysisResults({ analysis }) {
  const [query, setQuery] = useState('');
  const [statusFilter, setStatusFilter] = useState('all');
  const [sortKey, setSortKey] = useState('path');
  const [sortDirection, setSortDirection] = useState('asc');

  if (analysis.files.length === 0) {
    return <p className="muted">No Python source files were found in this repository.</p>;
  }

  function sortBy(key) {
    if (sortKey === key) setSortDirection((direction) => direction === 'asc' ? 'desc' : 'asc');
    else {
      setSortKey(key);
      setSortDirection(key === 'path' ? 'asc' : 'desc');
    }
  }

  const visibleFiles = analysis.files
    .filter((file) => {
      const matchesQuery = `${file.path} ${file.classes.map((item) => item.name).join(' ')} ${file.functions.map((item) => item.name).join(' ')}`
        .toLowerCase().includes(query.toLowerCase());
      const matchesStatus = statusFilter === 'all' || (statusFilter === 'issues' ? Boolean(file.error) : !file.error);
      return matchesQuery && matchesStatus;
    })
    .sort((left, right) => {
      const leftValue = sortKey === 'path' ? left.path : sortKey === 'status' ? (left.error ? 1 : 0) : left[sortKey].length;
      const rightValue = sortKey === 'path' ? right.path : sortKey === 'status' ? (right.error ? 1 : 0) : right[sortKey].length;
      const comparison = typeof leftValue === 'string' ? leftValue.localeCompare(rightValue) : leftValue - rightValue;
      return sortDirection === 'asc' ? comparison : -comparison;
    });
  const entryPoints = analysis.files.flatMap((file) => file.entry_points.map((entryPoint) => ({ path: file.path, entryPoint }))).slice(0, 8);

  const sortIndicator = (key) => sortKey === key ? (sortDirection === 'asc' ? ' ↑' : ' ↓') : '';

  return (
    <section className="analysis-panel" aria-labelledby="analysis-title">
      <div className="analysis-heading">
        <div>
          <p className="eyebrow">STATIC SOURCE ANALYSIS</p>
          <h2 id="analysis-title">Python file analysis</h2>
          <p className="muted">Parsed with AST. Repository code is not executed.</p>
        </div>
        <div className="summary-counts analysis-counts">
          <span><strong>{analysis.parsed_file_count}</strong> parsed</span>
          <span><strong>{analysis.file_count}</strong> {analysis.file_count === 1 ? 'Python file' : 'Python files'}</span>
          <span className={analysis.error_count ? 'count-warning' : ''}>
            <strong>{analysis.error_count}</strong> {analysis.error_count === 1 ? 'file issue' : 'file issues'}
          </span>
        </div>
      </div>

      <div className="entry-points">
        <div className="entry-points-heading">
          <h3>Likely entry points</h3>
          <span>{analysis.files.reduce((count, file) => count + file.entry_points.length, 0)} {analysis.files.reduce((count, file) => count + file.entry_points.length, 0) === 1 ? 'signal' : 'signals'}</span>
        </div>
        {entryPoints.length ? (
          <ul>
            {entryPoints.map(({ path, entryPoint }, index) => (
              <li key={`${path}:${entryPoint.kind}:${index}`}>
                <code>{path}</code>
                <span>{entryPoint.reason}{entryPoint.line ? ` · line ${entryPoint.line}` : ''}</span>
                <strong
                  className={`entry-point-badge ${entryPoint.confidence === 'high' ? 'signal-strong' : 'signal-filename'}`}
                  title={entryPoint.confidence === 'high' ? 'A code pattern indicates this may be an entry point.' : 'The filename suggests an entry point, but does not confirm it.'}
                >
                  {entryPoint.confidence === 'high' ? 'Code indicates' : 'Filename suggests'}
                </strong>
              </li>
            ))}
          </ul>
        ) : (
          <p className="muted">No common entry-point signals found. This heuristic may miss custom launch patterns.</p>
        )}
      </div>

      <div className="analysis-table-tools">
        <label className="analysis-search-label">
          <span>Find a file or symbol</span>
          <input type="search" value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Filter files…" />
        </label>
        <label className="analysis-filter-label">
          <span>Status</span>
          <select value={statusFilter} onChange={(event) => setStatusFilter(event.target.value)}>
            <option value="all">All files</option>
            <option value="parsed">Parsed</option>
            <option value="issues">Needs attention</option>
          </select>
        </label>
        <span className="analysis-visible-count">Showing {visibleFiles.length} of {analysis.file_count} {analysis.file_count === 1 ? 'file' : 'files'}</span>
      </div>
      <div className="analysis-table-scroll">
        <table className="analysis-table">
          <thead>
            <tr>
              {[
                ['path', 'File'],
                ['classes', 'Classes'],
                ['functions', 'Functions'],
                ['imports', 'Imports'],
                ['status', 'Status'],
              ].map(([key, label]) => (
                <th key={key} aria-sort={sortKey === key ? (sortDirection === 'asc' ? 'ascending' : 'descending') : 'none'}>
                  <button type="button" onClick={() => sortBy(key)}>{label}{sortIndicator(key)}</button>
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {visibleFiles.map((file) => (
              <tr key={file.path}>
                <td><code title={file.path}>{file.path}</code>{file.error && <small>{file.error_line ? `Line ${file.error_line}: ` : ''}{file.error}</small>}</td>
                <td>{file.classes.length}</td>
                <td>{file.functions.length}</td>
                <td>{file.imports.length}</td>
                <td><span className={`table-status${file.error ? ' has-error' : ''}`}>{file.error ? 'Needs attention' : 'Parsed'}</span></td>
              </tr>
            ))}
            {!visibleFiles.length && <tr><td className="analysis-no-match" colSpan="5">No files match these filters.</td></tr>}
          </tbody>
        </table>
      </div>
    </section>
  );
}

function DependencyResults({ graph }) {
  const dependenciesByFile = new Map();
  for (const edge of graph.edges) {
    if (!dependenciesByFile.has(edge.source)) dependenciesByFile.set(edge.source, []);
    dependenciesByFile.get(edge.source).push(edge);
  }

  return (
    <section className="analysis-panel dependency-panel" aria-labelledby="dependency-title">
      <div className="analysis-heading">
        <div>
          <p className="eyebrow">PROJECT STRUCTURE</p>
          <h2 id="dependency-title">File dependencies</h2>
          <p className="muted">Arrows show imports that resolve to another Python file in this upload.</p>
        </div>
        <div className="summary-counts analysis-counts">
          <span><strong>{graph.nodes.length}</strong> {graph.nodes.length === 1 ? 'Python file' : 'Python files'}</span>
          <span><strong>{graph.edges.length}</strong> {graph.edges.length === 1 ? 'internal link' : 'internal links'}</span>
          <span><strong>{graph.unresolved_import_count}</strong> {graph.unresolved_import_count === 1 ? 'external or unmatched import' : 'external or unmatched imports'}</span>
        </div>
      </div>
      {graph.nodes.length === 0 ? (
        <p className="muted">No Python files were found in this repository.</p>
      ) : graph.edges.length === 0 ? (
        <p className="muted">No imports between files in this repository were found.</p>
      ) : (
        <ul className="dependency-list">
          {graph.nodes.map((node) => {
            const outgoing = dependenciesByFile.get(node.path) || [];
            if (!outgoing.length) return null;
            return (
              <li className="dependency-row" key={node.path}>
                <code className="dependency-source">{node.path}</code>
                <span className="dependency-arrow" aria-hidden="true">→</span>
                <ul>
                  {outgoing.map((edge) => (
                    <li key={`${edge.target}:${edge.line}`}>
                      <code>{edge.target}</code>
                      <span>line {edge.line}</span>
                    </li>
                  ))}
                </ul>
              </li>
            );
          })}
        </ul>
      )}
    </section>
  );
}

function DependencyGraph({ graph, onOpenFile }) {
  const columns = 4;
  const rowCount = Math.max(1, Math.ceil(graph.nodes.length / columns));
  const height = Math.max(180, 46 + rowCount * 82);
  const positions = new Map(graph.nodes.map((node, index) => [
    node.path,
    { x: 54 + (index % columns) * 205, y: 38 + Math.floor(index / columns) * 82 },
  ]));
  const incoming = new Map(graph.nodes.map((node) => [node.path, 0]));
  graph.edges.forEach((edge) => incoming.set(edge.target, (incoming.get(edge.target) || 0) + 1));

  function openWithKeyboard(event, path) {
    if (event.key === 'Enter' || event.key === ' ') {
      event.preventDefault();
      onOpenFile(path);
    }
  }

  return (
    <div className="dependency-visual" role="region" aria-label="Interactive file dependency graph">
      {graph.nodes.length ? (
        <svg className="dependency-svg" viewBox={`0 0 850 ${height}`} role="img" aria-label={`${graph.nodes.length} Python files connected by ${graph.edges.length} internal imports`}>
          <defs>
            <marker id="dependency-arrow" markerWidth="7" markerHeight="7" refX="5" refY="3.5" orient="auto">
              <path d="M0 0L7 3.5L0 7z" fill="currentColor" />
            </marker>
          </defs>
          {graph.edges.map((edge, index) => {
            const source = positions.get(edge.source);
            const target = positions.get(edge.target);
            if (!source || !target) return null;
            return <line key={`${edge.source}:${edge.target}:${edge.line}:${index}`} className="dependency-edge" x1={source.x} y1={source.y} x2={target.x} y2={target.y} markerEnd="url(#dependency-arrow)" />;
          })}
          {graph.nodes.map((node) => {
            const point = positions.get(node.path);
            const references = incoming.get(node.path) || 0;
            const radius = 8 + Math.min(references, 8) * 1.5;
            const fileName = node.path.split('/').pop() || node.path;
            const label = fileName.length > 22 ? `${fileName.slice(0, 19)}…` : fileName;
            return (
              <g
                key={node.path}
                className="dependency-node"
                role="button"
                tabIndex={0}
                aria-label={`Open ${node.path} in Explorer. Referenced by ${references} ${references === 1 ? 'file' : 'files'}.`}
                onClick={() => onOpenFile(node.path)}
                onKeyDown={(event) => openWithKeyboard(event, node.path)}
              >
                <title>{`${node.path} · referenced by ${references} ${references === 1 ? 'file' : 'files'}`}</title>
                <circle cx={point.x} cy={point.y} r={radius} className={references ? 'referenced' : ''} />
                <text x={point.x + 19} y={point.y + 4}>{label}</text>
              </g>
            );
          })}
        </svg>
      ) : <p className="muted">No Python files are available to map.</p>}
      {graph.nodes.length > 0 && graph.edges.length === 0 && <p className="dependency-no-edges">No internal imports were found between files.</p>}
    </div>
  );
}

function ArchitectureResults({ overview, graph, onOpenFile }) {
  const mostReferenced = overview.most_referenced_files;
  const maxReferences = Math.max(1, ...mostReferenced.map((file) => file.referenced_by_count));

  return (
    <section className="analysis-panel architecture-panel" aria-labelledby="architecture-title">
      <div className="architecture-stat-row" aria-label="Architecture statistics">
        <article><strong>{overview.python_file_count}</strong><span>{overview.python_file_count === 1 ? 'Python file' : 'Python files'}</span></article>
        <article><strong>{overview.parsed_file_count}</strong><span>Parsed</span></article>
        <article><strong>{overview.internal_import_count}</strong><span>{overview.internal_import_count === 1 ? 'Internal import' : 'Internal imports'}</span></article>
        <article><strong>{overview.issue_count}</strong><span>{overview.issue_count === 1 ? 'File issue' : 'File issues'}</span></article>
      </div>
      <p className="architecture-summary">{overview.summary}</p>
      <div className="architecture-main-grid">
        <section className="architecture-graph-panel" aria-labelledby="dependency-graph-title">
          <div className="architecture-subheading"><div><h3 id="dependency-graph-title">Dependency graph</h3><p>Node size shows how many files import it. Select a node to locate it in Explorer.</p></div><span>{graph.edges.length} {graph.edges.length === 1 ? 'edge' : 'edges'}</span></div>
          <DependencyGraph graph={graph} onOpenFile={onOpenFile} />
        </section>
        <aside className="most-referenced-panel" aria-labelledby="most-referenced-title">
          <h3 id="most-referenced-title">Most referenced files</h3>
          {mostReferenced.length ? (
            <ol className="reference-list">
              {mostReferenced.map((file) => (
                <li key={file.path}>
                  <button type="button" onClick={() => onOpenFile(file.path)} title={`Open ${file.path} in Explorer`}>
                    <code>{file.path}</code>
                    <span>{file.referenced_by_count} {file.referenced_by_count === 1 ? 'import' : 'imports'}</span>
                    <span className="reference-bar"><i style={{ width: `${(file.referenced_by_count / maxReferences) * 100}%` }} /></span>
                  </button>
                </li>
              ))}
            </ol>
          ) : <p className="muted">No internal imports connect project files yet.</p>}
        </aside>
      </div>
      <section className="architecture-components-panel" aria-labelledby="code-areas-title">
        <h3 id="code-areas-title">Top-level code areas</h3>
        {overview.components.length ? (
          <ul className="architecture-components">
            {overview.components.map((component) => (
              <li key={component.name}>
                <strong>{component.name}</strong>
                <span>{component.parsed_file_count} of {component.file_count} parsed</span>
                <small>{component.outgoing_imports} outgoing · {component.incoming_imports} incoming imports</small>
              </li>
            ))}
          </ul>
        ) : <p className="muted">No Python code areas found.</p>}
      </section>
      <p className="field-hint">This overview describes observed structure; it does not prove the project's runtime architecture.</p>
    </section>
  );
}

function SymbolSearchResults({ search }) {
  return (
    <section className="analysis-panel symbol-search-panel" aria-labelledby="symbol-search-title">
      <div className="analysis-heading">
        <div>
          <p className="eyebrow">CODE LOOKUP</p>
          <h2 id="symbol-search-title">Symbol search</h2>
          <p className="muted">Names matching “{search.query}” · {search.total} result{search.total === 1 ? '' : 's'}</p>
        </div>
      </div>
      {search.results.length ? (
        <ul className="symbol-search-results">
          {search.results.map((result) => (
            <li key={`${result.path}:${result.line}:${result.kind}:${result.name}`}>
              <span className="symbol-kind">{result.kind}</span>
              <strong>{result.name}</strong>
              <code>{result.path}:{result.line}</code>
            </li>
          ))}
        </ul>
      ) : <p className="muted">No class or function names matched that search.</p>}
    </section>
  );
}

function RepositoryAnswerResults({ result }) {
  return (
    <section className="analysis-panel evidence-panel" aria-labelledby="evidence-title">
      <div className="analysis-heading">
        <div>
          <p className="eyebrow">REPOSITORY Q&amp;A</p>
          <h2 id="evidence-title">Answer</h2>
          <p className="muted">Question: “{result.question}”</p>
        </div>
        <div className="summary-counts analysis-counts">
          <span><strong>{result.citations.length}</strong> source{result.citations.length === 1 ? '' : 's'}</span>
        </div>
      </div>
      <p className="repository-answer-text">{result.answer}</p>
      {result.citations.length ? (
        <div className="evidence-list">
          {result.citations.map((item) => (
            <article className="evidence-card" key={`${item.source_id}:${item.path}:${item.line_start}`}>
              <div className="evidence-card-heading">
                <code>[{item.source_id}] {item.path}:{item.line_start}-{item.line_end}</code>
                <span>Citation verified</span>
              </div>
              <pre><code>{item.snippet}</code></pre>
            </article>
          ))}
        </div>
      ) : <p className="muted">No source citations were returned.</p>}
    </section>
  );
}

function PlanCitations({ citations }) {
  if (!citations.length) return null;
  return (
    <ul className="planner-citations">
      {citations.map((citation) => (
        <li key={`${citation.source_id}:${citation.path}:${citation.line_start}`}>
          <code>[{citation.source_id}] {citation.path}:{citation.line_start}-{citation.line_end}</code>
        </li>
      ))}
    </ul>
  );
}

function UpgradePlanResults({ plan }) {
  return (
    <section className="analysis-panel upgrade-plan-panel" aria-labelledby="upgrade-plan-title">
      <div className="analysis-heading">
        <div>
          <p className="eyebrow">READ-ONLY AGENT WORKFLOW</p>
          <h2 id="upgrade-plan-title">Change impact plan</h2>
          <p className="muted">Request: “{plan.change_request}”</p>
        </div>
        <div className="summary-counts analysis-counts">
          <span><strong>{plan.evidence_count}</strong> evidence snippets</span>
          <span>{plan.insufficient_evidence ? 'Limited evidence' : 'Citations checked'}</span>
        </div>
      </div>
      <p className="architecture-summary">{plan.impact_summary}</p>
      <div className="upgrade-plan-columns">
        <section>
          <h3>Verified findings</h3>
          {plan.verified_findings.length ? plan.verified_findings.map((item, index) => (
            <article className="planner-item" key={`finding-${index}`}>
              <p>{item.finding}</p>
              <PlanCitations citations={item.citations} />
            </article>
          )) : <p className="muted">No repository findings had verifiable citations.</p>}
        </section>
        <section>
          <h3>Recommendations</h3>
          {plan.recommendations.length ? plan.recommendations.map((item, index) => (
            <article className="planner-item" key={`recommendation-${index}`}>
              <p>{item.recommendation}</p>
              <PlanCitations citations={item.citations} />
            </article>
          )) : <p className="muted">No recommendations were generated.</p>}
        </section>
        <section>
          <h3>Roadmap</h3>
          {plan.roadmap.length ? (
            <ol className="planner-roadmap">
              {plan.roadmap.map((step, index) => (
                <li className="planner-item" key={`step-${index}`}>
                  <strong>{step.title}</strong>
                  <p>{step.description}</p>
                  <PlanCitations citations={step.citations} />
                  {step.risks.length > 0 && (
                    <ul className="planner-risks">
                      {step.risks.map((risk, riskIndex) => <li key={riskIndex}>{risk}</li>)}
                    </ul>
                  )}
                </li>
              ))}
            </ol>
          ) : <p className="muted">No roadmap steps were generated.</p>}
        </section>
        <section>
          <h3>Assumptions</h3>
          {plan.assumptions.length ? (
            <ul className="planner-assumptions">
              {plan.assumptions.map((assumption, index) => <li key={index}>{assumption}</li>)}
            </ul>
          ) : <p className="muted">No additional assumptions were listed.</p>}
        </section>
      </div>
      <details className="planner-activity">
        <summary>Agent activity</summary>
        <ol>{plan.activity_log.map((activity, index) => <li key={index}>{activity}</li>)}</ol>
      </details>
      <p className="field-hint">This plan is advisory. It does not change repository files. Recommendations and assumptions are not verified facts.</p>
    </section>
  );
}

function GeneratedTestsResults({ result }) {
  return (
    <section className="analysis-panel generated-tests-panel" aria-labelledby="generated-tests-title">
      <div className="analysis-heading">
        <div>
          <p className="eyebrow">LOCAL TEST GENERATION</p>
          <h2 id="generated-tests-title">Generated test files</h2>
          <p className="muted">Request: “{result.instruction}”</p>
        </div>
        <div className="summary-counts analysis-counts">
          <span><strong>{result.files.length}</strong> test file{result.files.length === 1 ? '' : 's'}</span>
          <span><strong>{result.evidence_count}</strong> source snippets</span>
        </div>
      </div>
      {result.message && <p className="repository-answer-text">{result.message}</p>}
      {result.files.map((file) => (
        <article className="generated-test-file" key={file.filename}>
          <div className="evidence-card-heading">
            <code>{file.filename}</code>
            <span>{file.citations.length} verified source{file.citations.length === 1 ? '' : 's'}</span>
          </div>
          <pre><code>{file.content}</code></pre>
          <PlanCitations citations={file.citations} />
        </article>
      ))}
      {result.run_id && <p className="field-hint">Saved under this upload’s generated-tests folder. The original repository files are unchanged. Execution in Docker is the next step.</p>}
      <details className="planner-activity">
        <summary>Agent activity</summary>
        <ol>{result.activity_log.map((activity, index) => <li key={index}>{activity}</li>)}</ol>
      </details>
    </section>
  );
}

function RepositoryToolPage({ page, state, actions }) {
  const pageConfig = {
    search: {
      title: 'Find classes and functions',
      help: 'Search parsed Python names and see the source file and line.',
      label: 'Name or partial name',
      placeholder: 'e.g. process, User, create_',
      value: state.symbolQuery,
      onChange: state.setSymbolQuery,
      onSubmit: actions.search,
      button: state.isSearchingSymbols ? 'Searching…' : 'Search symbols',
      error: state.symbolSearchError,
    },
    qa: {
      title: 'Ask about this repository',
      help: 'Answers use the local model and include citations to matching source.',
      label: 'Question',
      placeholder: "e.g. Where is a user's password hashed?",
      value: state.repositoryQuestion,
      onChange: state.setRepositoryQuestion,
      onSubmit: actions.ask,
      button: state.isAskingRepository ? 'Asking local model…' : 'Ask with verified sources',
      error: state.questionError,
    },
    plan: {
      title: 'Plan a repository change',
      help: 'Build an evidence-backed impact plan with recommendations, risks, and next steps.',
      label: 'Change request',
      placeholder: 'e.g. Plan adding Django REST Framework to this project',
      value: state.changeRequest,
      onChange: state.setChangeRequest,
      onSubmit: actions.plan,
      button: state.isPlanningChange ? 'Planning locally…' : 'Create change plan',
      error: state.planError,
    },
    tests: {
      title: 'Generate unit tests',
      help: 'Draft reviewable unittest files from matching source. Original files stay untouched.',
      label: 'Test request',
      placeholder: 'e.g. Generate tests for the normalize_name function',
      value: state.testInstruction,
      onChange: state.setTestInstruction,
      onSubmit: actions.tests,
      button: state.isGeneratingTests ? 'Generating locally…' : 'Generate test files',
      error: state.testGenerationError,
    },
  }[page];

  if (!pageConfig) return null;
  const busy = state.isAnalyzing || state.isLoadingDependencies || state.isLoadingArchitecture || state.isSearchingSymbols || state.isAskingRepository || state.isPlanningChange || state.isGeneratingTests;

  return (
    <div className="tool-page-grid">
      <section className="tool-page-card">
        <div className="tool-page-intro"><p className="eyebrow">LOCAL TOOL</p><h2>{pageConfig.title}</h2><p>{pageConfig.help}</p></div>
        <form className="app-tool-form" onSubmit={pageConfig.onSubmit}>
          <label htmlFor={`page-tool-${page}`}>{pageConfig.label}</label>
          {page === 'search' ? (
            <div className="tool-search-row">
              <input id="page-tool-search" type="search" value={pageConfig.value} onChange={(event) => pageConfig.onChange(event.target.value)} maxLength={100} placeholder={pageConfig.placeholder} disabled={busy} />
              <select aria-label="Symbol type" value={state.symbolKind} onChange={(event) => state.setSymbolKind(event.target.value)} disabled={busy}>
                <option value="all">Classes and functions</option><option value="class">Classes only</option><option value="function">Functions only</option>
              </select>
            </div>
          ) : (
            <textarea id={`page-tool-${page}`} value={pageConfig.value} onChange={(event) => pageConfig.onChange(event.target.value)} maxLength={500} rows={4} placeholder={pageConfig.placeholder} disabled={busy} />
          )}
          <button className="app-primary-button" type="submit" disabled={!pageConfig.value.trim() || busy}>{pageConfig.button}<span aria-hidden="true">→</span></button>
          {pageConfig.error && <p className="app-error" role="alert">{pageConfig.error}</p>}
        </form>
      </section>
      {page === 'search' && state.symbolSearch && <SymbolSearchResults search={state.symbolSearch} />}
      {page === 'qa' && state.questionResult && <RepositoryAnswerResults result={state.questionResult} />}
      {page === 'plan' && state.upgradePlan && <UpgradePlanResults plan={state.upgradePlan} />}
      {page === 'tests' && state.generatedTests && <GeneratedTestsResults result={state.generatedTests} />}
    </div>
  );
}

export default function App() {
  const localMode = Boolean(window.codebaseIntelLocal?.enabled);
  const localProjectId = localMode ? window.location.pathname.match(/^\/projects\/([a-f0-9]+)\/?/)?.[1] : null;
  const [selectedFile, setSelectedFile] = useState(null);
  const [repository, setRepository] = useState(null);
  const [analysis, setAnalysis] = useState(null);
  const [dependencyGraph, setDependencyGraph] = useState(null);
  const [architecture, setArchitecture] = useState(null);
  const [symbolSearch, setSymbolSearch] = useState(null);
  const [questionResult, setQuestionResult] = useState(null);
  const [upgradePlan, setUpgradePlan] = useState(null);
  const [generatedTests, setGeneratedTests] = useState(null);
  const [activeTool, setActiveTool] = useState('ask');
  const localInitialPage = localMode ? ({ overview: 'workspace', workspace: 'workspace', analysis: 'analysis', dependencies: 'dependencies', architecture: 'architecture', search: 'search', qa: 'qa', plan: 'plan', tests: 'tests' }[window.location.pathname.split('/')[3]] || 'workspace') : 'workspace';
  const [activePage, setActivePage] = useState(localInitialPage);
  const [selectedExplorerFile, setSelectedExplorerFile] = useState('');
  const [uploadExpiresAt, setUploadExpiresAt] = useState(null);
  const [clockNow, setClockNow] = useState(Date.now());
  const [openFile, setOpenFile] = useState(null);
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
  const [mobileNavOpen, setMobileNavOpen] = useState(false);
  const [symbolQuery, setSymbolQuery] = useState('');
  const [symbolKind, setSymbolKind] = useState('all');
  const [repositoryQuestion, setRepositoryQuestion] = useState('');
  const [changeRequest, setChangeRequest] = useState('');
  const [testInstruction, setTestInstruction] = useState('');
  const [error, setError] = useState('');
  const [analysisError, setAnalysisError] = useState('');
  const [dependencyError, setDependencyError] = useState('');
  const [architectureError, setArchitectureError] = useState('');
  const [symbolSearchError, setSymbolSearchError] = useState('');
  const [questionError, setQuestionError] = useState('');
  const [planError, setPlanError] = useState('');
  const [testGenerationError, setTestGenerationError] = useState('');
  const [isUploading, setIsUploading] = useState(false);
  const [isAnalyzing, setIsAnalyzing] = useState(false);
  const [isLoadingDependencies, setIsLoadingDependencies] = useState(false);
  const [isLoadingArchitecture, setIsLoadingArchitecture] = useState(false);
  const [isSearchingSymbols, setIsSearchingSymbols] = useState(false);
  const [isAskingRepository, setIsAskingRepository] = useState(false);
  const [isPlanningChange, setIsPlanningChange] = useState(false);
  const [isGeneratingTests, setIsGeneratingTests] = useState(false);

  useEffect(() => {
    document.body.dataset.appPage = repository ? 'true' : 'false';
    return () => { delete document.body.dataset.appPage; };
  }, [repository]);

  useEffect(() => {
    if (!localMode || !localProjectId) return;
    let cancelled = false;
    fetch(`/api/projects/${localProjectId}`, { headers: { 'X-Local-Token': window.codebaseIntelLocal.token } })
      .then(async (response) => {
        if (!response.ok) throw new Error(await response.text());
        return response.json();
      })
      .then((data) => {
        if (cancelled) return;
        setRepository(data);
        setAnalysis(data.analysis);
        setDependencyGraph(data.dependencies);
        setArchitecture(data.architecture);
      })
      .catch((reason) => { if (!cancelled) setError(`Could not open local project: ${reason.message}`); });
    return () => { cancelled = true; };
  }, [localMode, localProjectId]);

  useEffect(() => {
    if (!localMode) return undefined;
    const syncPage = () => {
      const slug = window.location.pathname.split('/')[3];
      setActivePage(({ overview: 'workspace', workspace: 'workspace', analysis: 'analysis', dependencies: 'dependencies', architecture: 'architecture', search: 'search', qa: 'qa', plan: 'plan', tests: 'tests' }[slug]) || 'workspace');
    };
    window.addEventListener('popstate', syncPage);
    return () => window.removeEventListener('popstate', syncPage);
  }, [localMode]);

  useEffect(() => {
    if (!uploadExpiresAt) return undefined;
    const timer = window.setInterval(() => setClockNow(Date.now()), 60_000);
    return () => window.clearInterval(timer);
  }, [uploadExpiresAt]);

  useEffect(() => {
    if (activePage !== 'workspace' || !selectedExplorerFile) return undefined;
    const frame = window.requestAnimationFrame(() => {
      const target = [...document.querySelectorAll('[data-explorer-path]')]
        .find((element) => element.getAttribute('data-explorer-path') === selectedExplorerFile);
      target?.scrollIntoView({ block: 'center', behavior: 'smooth' });
      target?.focus({ preventScroll: true });
    });
    return () => window.cancelAnimationFrame(frame);
  }, [activePage, selectedExplorerFile]);

  function handleFileChange(event) {
    const file = event.target.files?.[0] ?? null;
    setSelectedFile(null);
    setRepository(null);
    setAnalysis(null);
    setDependencyGraph(null);
    setArchitecture(null);
    setSymbolSearch(null);
    setQuestionResult(null);
    setUpgradePlan(null);
    setGeneratedTests(null);
    setSymbolQuery('');
    setError('');
    setAnalysisError('');
    setDependencyError('');
    setArchitectureError('');
    setSymbolSearchError('');
    setRepositoryQuestion('');
    setChangeRequest('');
    setTestInstruction('');
    setQuestionError('');
    setPlanError('');
    setTestGenerationError('');
    setActivePage('workspace');
    setUploadExpiresAt(null);
    setSelectedExplorerFile('');

    if (!file) return;
    if (!file.name.toLowerCase().endsWith('.zip')) {
      setError('Choose a .zip file.');
      event.target.value = '';
      return;
    }
    if (file.size > MAX_UPLOAD_BYTES) {
      setError('This ZIP is larger than the 10 MB upload limit.');
      event.target.value = '';
      return;
    }

    setSelectedFile(file);
  }

  async function handleUpload(event) {
    event.preventDefault();
    if (!selectedFile || isUploading) return;

    setIsUploading(true);
    setError('');
    setRepository(null);
    setAnalysis(null);
    setDependencyGraph(null);
    setArchitecture(null);
    setSymbolSearch(null);
    setQuestionResult(null);
    setUpgradePlan(null);
    setGeneratedTests(null);
    setAnalysisError('');
    setDependencyError('');
    setArchitectureError('');
    setSymbolSearchError('');
    setQuestionError('');
    setPlanError('');
    setTestGenerationError('');
    const uploadStartedAt = Date.now();
    try {
      const response = await fetch(`${API_BASE_URL}/repositories/upload`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/zip' },
        body: selectedFile,
      });
      const result = await response.json().catch(() => ({}));
      if (!response.ok) {
        throw new Error(result.detail || `Upload failed (${response.status}).`);
      }
      setRepository(result);
      setActivePage('workspace');
      setUploadExpiresAt(uploadStartedAt + UPLOAD_TTL_MS);
      setClockNow(Date.now());
    } catch (uploadError) {
      setError(
        uploadError instanceof TypeError
          ? 'Could not reach the API. Check that the backend is running and CORS allows this frontend address.'
          : uploadError.message,
      );
    } finally {
      setIsUploading(false);
    }
  }

  async function handleAnalyze() {
    if (!repository || isAnalyzing) return;

    setIsAnalyzing(true);
    setAnalysis(null);
    setAnalysisError('');
    try {
      const response = await fetch(
        `${API_BASE_URL}/repositories/${repository.repository_id}/analysis`,
      );
      const result = await response.json().catch(() => ({}));
      if (!response.ok) {
        throw new Error(result.detail || `Analysis failed (${response.status}).`);
      }
      setAnalysis(result);
      setActivePage('analysis');
    } catch (requestError) {
      setAnalysisError(
        requestError instanceof TypeError
          ? 'Could not reach the API. Check that the backend is running and CORS allows this frontend address.'
          : requestError.message,
      );
    } finally {
      setIsAnalyzing(false);
    }
  }

  async function handleLoadDependencies() {
    if (!repository || isLoadingDependencies) return;

    setIsLoadingDependencies(true);
    setDependencyGraph(null);
    setDependencyError('');
    try {
      const response = await fetch(
        `${API_BASE_URL}/repositories/${repository.repository_id}/dependencies`,
      );
      const result = await response.json().catch(() => ({}));
      if (!response.ok) {
        throw new Error(result.detail || `Dependency analysis failed (${response.status}).`);
      }
      setDependencyGraph(result);
      setActivePage('dependencies');
    } catch (requestError) {
      setDependencyError(
        requestError instanceof TypeError
          ? 'Could not reach the API. Check that the backend is running and CORS allows this frontend address.'
          : requestError.message,
      );
    } finally {
      setIsLoadingDependencies(false);
    }
  }

  async function handleLoadArchitecture() {
    if (!repository || isLoadingArchitecture) return;

    setIsLoadingArchitecture(true);
    setArchitecture(null);
    setArchitectureError('');
    try {
      const [architectureResponse, dependenciesResponse] = await Promise.all([
        fetch(`${API_BASE_URL}/repositories/${repository.repository_id}/architecture`),
        fetch(`${API_BASE_URL}/repositories/${repository.repository_id}/dependencies`),
      ]);
      const [architectureResult, dependenciesResult] = await Promise.all([
        architectureResponse.json().catch(() => ({})),
        dependenciesResponse.json().catch(() => ({})),
      ]);
      if (!architectureResponse.ok) {
        throw new Error(architectureResult.detail || `Architecture overview failed (${architectureResponse.status}).`);
      }
      if (!dependenciesResponse.ok) {
        throw new Error(dependenciesResult.detail || `Dependency graph failed (${dependenciesResponse.status}).`);
      }
      setArchitecture(architectureResult);
      setDependencyGraph(dependenciesResult);
      setActivePage('architecture');
    } catch (requestError) {
      setArchitectureError(
        requestError instanceof TypeError
          ? 'Could not reach the API. Check that the backend is running and CORS allows this frontend address.'
          : requestError.message,
      );
    } finally {
      setIsLoadingArchitecture(false);
    }
  }

  async function handleSymbolSearch(event) {
    event.preventDefault();
    if (!repository || isSearchingSymbols || !symbolQuery.trim()) return;

    setIsSearchingSymbols(true);
    setSymbolSearch(null);
    setSymbolSearchError('');
    try {
      const params = new URLSearchParams({ q: symbolQuery.trim(), kind: symbolKind });
      const response = await fetch(
        `${API_BASE_URL}/repositories/${repository.repository_id}/symbols?${params}`,
      );
      const result = await response.json().catch(() => ({}));
      if (!response.ok) {
        throw new Error(result.detail || `Symbol search failed (${response.status}).`);
      }
      setSymbolSearch(result);
      setActivePage('search');
    } catch (requestError) {
      setSymbolSearchError(
        requestError instanceof TypeError
          ? 'Could not reach the API. Check that the backend is running and CORS allows this frontend address.'
          : requestError.message,
      );
    } finally {
      setIsSearchingSymbols(false);
    }
  }

  async function handleAskRepository(event) {
    event.preventDefault();
    if (!repository || isAskingRepository || !repositoryQuestion.trim()) return;

    setIsAskingRepository(true);
    setQuestionResult(null);
    setQuestionError('');
    try {
      const response = await fetch(
        `${API_BASE_URL}/repositories/${repository.repository_id}/questions`,
        {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ question: repositoryQuestion.trim() }),
        },
      );
      const result = await response.json().catch(() => ({}));
      if (!response.ok) {
        throw new Error(result.detail || `Question failed (${response.status}).`);
      }
      setQuestionResult(result);
      setActivePage('qa');
    } catch (requestError) {
      setQuestionError(
        requestError instanceof TypeError
          ? 'Could not reach the API. Check that the backend is running and CORS allows this frontend address.'
          : requestError.message,
      );
    } finally {
      setIsAskingRepository(false);
    }
  }

  async function handlePlanChange(event) {
    event.preventDefault();
    if (!repository || isPlanningChange || !changeRequest.trim()) return;

    setIsPlanningChange(true);
    setUpgradePlan(null);
    setPlanError('');
    try {
      const response = await fetch(
        `${API_BASE_URL}/repositories/${repository.repository_id}/plans`,
        {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ change_request: changeRequest.trim() }),
        },
      );
      const result = await response.json().catch(() => ({}));
      if (!response.ok) {
        throw new Error(result.detail || `Planning failed (${response.status}).`);
      }
      setUpgradePlan(result);
      setActivePage('plan');
    } catch (requestError) {
      setPlanError(
        requestError instanceof TypeError
          ? 'Could not reach the API. Check that the backend is running and CORS allows this frontend address.'
          : requestError.message,
      );
    } finally {
      setIsPlanningChange(false);
    }
  }

  async function handleGenerateTests(event) {
    event.preventDefault();
    if (!repository || isGeneratingTests || !testInstruction.trim()) return;

    setIsGeneratingTests(true);
    setGeneratedTests(null);
    setTestGenerationError('');
    try {
      const response = await fetch(
        `${API_BASE_URL}/repositories/${repository.repository_id}/tests/generate`,
        {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ instruction: testInstruction.trim() }),
        },
      );
      const result = await response.json().catch(() => ({}));
      if (!response.ok) {
        throw new Error(result.detail || `Test generation failed (${response.status}).`);
      }
      setGeneratedTests(result);
      setActivePage('tests');
    } catch (requestError) {
      setTestGenerationError(
        requestError instanceof TypeError
          ? 'Could not reach the API. Check that the backend is running and CORS allows this frontend address.'
          : requestError.message,
      );
    } finally {
      setIsGeneratingTests(false);
    }
  }

  function openFileInExplorer(path) {
    setSelectedExplorerFile(path);
    setActivePage('workspace');
    if (localMode && localProjectId) {
      const encoded = path.split('/').map(encodeURIComponent).join('/');
      fetch(`/api/projects/${localProjectId}/files/${encoded}`, { headers: { 'X-Local-Token': window.codebaseIntelLocal.token } })
        .then(async (response) => {
          if (!response.ok) throw new Error(await response.text());
          return response.json();
        })
        .then(setOpenFile)
        .catch((reason) => setError(`Could not open file: ${reason.message}`));
    }
    setMobileNavOpen(false);
  }

  function startNewRepository() {
    setRepository(null);
    setSelectedFile(null);
    setSelectedExplorerFile('');
    setUploadExpiresAt(null);
    setActivePage('workspace');
    setError('');
    setAnalysis(null);
    setDependencyGraph(null);
    setArchitecture(null);
    setSymbolSearch(null);
    setQuestionResult(null);
    setUpgradePlan(null);
    setGeneratedTests(null);
  }

  function navigateToPage(page) {
    setMobileNavOpen(false);
    setActivePage(page);
    if (localMode && localProjectId) {
      const slug = page === 'workspace' ? 'overview' : page;
      window.history.pushState({}, '', `/projects/${localProjectId}/${slug}`);
    }
    if (page === 'analysis' && !analysis) handleAnalyze();
    if (page === 'dependencies' && !dependencyGraph) handleLoadDependencies();
    if (page === 'architecture' && (!architecture || !dependencyGraph)) handleLoadArchitecture();
  }

  return (
    <div className={`wb${repository ? ' app-mode' : ' landing-mode'}${localMode ? ' local-mode' : ''}`}>
      <div className="wrap">
        <header className="topbar">
          <div className="brand">
            <span className="logo" aria-hidden="true">C</span>
            <span>Agentic <span className="sep">/</span> Codebase Intelligence</span>
          </div>
          {repository ? (
            <div className="app-topbar-meta">
              <button type="button" className="mobile-nav-toggle" aria-expanded={mobileNavOpen} onClick={() => setMobileNavOpen((open) => !open)}><span aria-hidden="true">☰</span> Menu</button>
              <div className="topbar-repo"><span>{localMode ? 'Project' : 'Repository'}</span><strong>{localMode ? repository.name : repository.repository_id.slice(0, 8)}</strong></div>
              <div><span>Files</span><strong>{repository.file_count} {repository.file_count === 1 ? 'file' : 'files'}</strong></div>
              <div><span>{localMode ? 'Access' : 'Auto-delete'}</span><strong>{localMode ? 'Read-only: your files are never modified' : `in ${formatTimeRemaining(uploadExpiresAt, clockNow)}`}</strong></div>
              <span className="app-status"><i aria-hidden="true" />Loaded</span>
              {!localMode && <button type="button" className="new-repository-button" onClick={startNewRepository}>New repository</button>}
            </div>
          ) : !localMode && <span className="pill"><i aria-hidden="true" />LOCAL FIRST · PYTHON FOCUS</span>}
        </header>

        {!repository && !localMode && <>
        <section className="hero" aria-labelledby="hero-title">
          <div className="hero-copy">
            <p className="coord"><span><b>Local first</b> · evidence led</span><span aria-hidden="true">/</span><span><b>Python</b> repositories</span></p>
            <h1 id="hero-title">Understand the codebase.<span className="second">Make changes with <em>context.</em></span></h1>
            <p className="lede">Explore code structure, ask questions with verified sources, and plan changes with a local model.</p>
          </div>
          <figure className="schematic" aria-label="Workflow: repository ZIP to Python structure to cited evidence">
            <span className="corner c1" aria-hidden="true" />
            <span className="corner c2" aria-hidden="true" />
            <figcaption className="schematic-head"><span>Local analysis flow</span><span>source → evidence</span></figcaption>
            <svg viewBox="0 0 420 220" aria-hidden="true">
              <path className="edge hot" d="M110 50 H165 V110 H200" />
              <path className="edge" d="M110 50 H165 V180 H200" />
              <path className="edge hot" d="M310 110 H345 V50 H300" />
              <g className="node hot"><rect x="20" y="34" width="90" height="32" /><text x="34" y="54">repo.zip</text></g>
              <g className="node hot"><rect x="200" y="94" width="110" height="32" /><text x="212" y="114">Python AST</text></g>
              <g className="node"><rect x="200" y="164" width="110" height="32" /><text x="212" y="184">file imports</text></g>
              <g className="node hot"><rect x="200" y="34" width="100" height="32" /><text x="212" y="54">evidence</text></g>
              <text className="note" x="20" y="100">{'↳ symbols + files'}</text>
              <text className="note" x="20" y="116">{'  stays local'}</text>
              <text className="note" x="352" y="86">cite</text>
            </svg>
          </figure>
        </section>

        <div className="rule" aria-hidden="true"><span>Workspace</span></div>
        </>}

        <div className={repository ? 'app-layout' : 'landing-layout'}>
        {repository && <AppSidebar
          activePage={activePage}
          collapsed={sidebarCollapsed}
          mobileOpen={mobileNavOpen}
          onNavigate={navigateToPage}
          onToggleCollapse={() => setSidebarCollapsed((collapsed) => !collapsed)}
          onCloseMobile={() => setMobileNavOpen(false)}
          localMode={localMode}
        />}
        <main className={repository || localMode ? 'app-main' : 'landing-main'}>
        {localMode && !repository && <p className="page-loading" role="status">Opening the analyzed project…</p>}
        {activePage === 'workspace' ? (
          <div className="grid">
        <section className="sheet" aria-labelledby="workspace-title">
          <div className="sheet-body">
            <p className="tag"><b>01</b> Source</p>
            <h2 id="workspace-title">Repository explorer</h2>
            <p className="sub">Upload a ZIP to inspect its supported files and folders.</p>

          <form className="sheet-form" onSubmit={handleUpload}>
            <div className="field">
            <label className="lbl" htmlFor="repository-zip">Repository ZIP</label>
            <div className="drop">
              <span className="drop-ico" aria-hidden="true">↑</span>
              <span className="drop-text">
                <strong>{selectedFile ? 'Replace file' : 'Choose file'}</strong>
                <span className="fname">{selectedFile ? `${selectedFile.name} · ${(selectedFile.size / (1024 * 1024)).toFixed(2)} MB` : 'No file chosen'}</span>
              </span>
            <input
              id="repository-zip"
              name="file"
              type="file"
              accept=".zip,application/zip,application/x-zip-compressed"
              onChange={handleFileChange}
              disabled={isUploading || isAnalyzing || isLoadingDependencies || isLoadingArchitecture || isSearchingSymbols || isAskingRepository || isPlanningChange || isGeneratingTests}
            />
            </div>
            <div className="hint" id="upload-hint"><p>Maximum size: 10 MB. Secret files and binaries are skipped.</p></div>
            </div>
            {error && <p className="error-box" role="alert">{error}</p>}
            <div className="actions">
              <button className="btn" type="submit" disabled={!selectedFile || isUploading || isAnalyzing || isLoadingDependencies || isLoadingArchitecture || isSearchingSymbols || isAskingRepository || isPlanningChange || isGeneratingTests} data-state={isUploading ? 'uploading' : 'idle'} aria-busy={isUploading}>
                <span>{isUploading ? 'Uploading…' : 'Upload repository'}</span><span aria-hidden="true">→</span>
              </button>
              <p className="wake-note" aria-live="polite">{isUploading ? 'Reading and checking repository files…' : 'Files are inspected locally by this application.'}</p>
            </div>
          </form>
          </div>
          <div className="title-block" aria-hidden="true">
            <div><span>Format</span>.zip</div><div><span>Limit</span>10 MB</div><div><span>Lang</span>Python</div>
          </div>
        </section>

        <section className="repository-panel board" aria-label="Uploaded repository contents" aria-busy={isUploading}>
          {repository ? (
            <>
              <div className="results-body">
              <div className="stats" aria-label="Repository file counts">
                <div className="stat"><dt>{repository.file_count === 1 ? 'File' : 'Files'}</dt><dd>{repository.file_count}</dd></div>
                <div className="stat hot"><dt>{repository.python_file_count === 1 ? 'Python file' : 'Python files'}</dt><dd>{repository.python_file_count}</dd></div>
                <div className="stat"><dt>{localMode ? 'Size' : 'Extracted size'}</dt><dd className="stat-id">{formatBytes(repository.extracted_size_bytes)}</dd></div>
              </div>
              <div className="repository-summary results-head">
                <div>
                  <p className="eyebrow">Repository loaded</p>
                  <h2>{localMode ? repository.name : `Repository ${repository.repository_id.slice(0, 8)}`}</h2>
                </div>
              </div>
              <div className="tree-wrap">
                <p className="tree-label"><span>File tree</span><span className="legend"><span className="tree-dot" aria-hidden="true" />Python</span></p>
                <div className="tree-container"><FileTree nodes={repository.tree} selectedPath={selectedExplorerFile} onSelectFile={localMode ? openFileInExplorer : setSelectedExplorerFile} /></div>
                {localMode && openFile && <section className="local-file-viewer" aria-label={`File contents: ${openFile.path}`}><header><strong>{openFile.path.split('/').pop()}</strong><code>{openFile.path}</code><button type="button" onClick={() => setOpenFile(null)} aria-label="Close file">×</button></header><pre><code>{openFile.content}</code></pre></section>}
                {selectedExplorerFile && <p className="explorer-selection"><span>Selected in Explorer</span><code>{selectedExplorerFile}</code></p>}
              </div>
              <section className="tool-workbench" aria-label="Repository tools">
                <div className="tool-workbench-heading">
                  <div>
                    <p className="eyebrow">02 <span className="eyebrow-rule">/</span> WORKBENCH</p>
                    <p className="field-hint">Inspect, question, or plan against verified source.</p>
                  </div>
                  <span className="workbench-status"><span aria-hidden="true" />Source grounded</span>
                </div>
                <div className="tool-tabs" role="tablist" aria-label="Repository tools">
                  {[
                    ['symbols', 'Find symbols', '01'],
                    ['ask', 'Ask repository', '02'],
                    ['plan', 'Plan a change', '03'],
                    ['tests', 'Draft tests', '04'],
                  ].map(([tool, label, number]) => (
                    <button
                      key={tool}
                      id={`tool-tab-${tool}`}
                      className={`tool-tab${activeTool === tool ? ' is-active' : ''}`}
                      type="button"
                      role="tab"
                      aria-selected={activeTool === tool}
                      aria-controls="active-tool-panel"
                      onClick={() => setActiveTool(tool)}
                    >
                      <span>{number}</span>{label}
                    </button>
                  ))}
                </div>
                <div className="tool-pane" id="active-tool-panel" role="tabpanel" aria-labelledby={`tool-tab-${activeTool}`}>
                {activeTool === 'symbols' && <>
              <form className="symbol-search-form" onSubmit={handleSymbolSearch}>
                <div className="symbol-search-copy">
                  <label className="field-label" htmlFor="symbol-query">Search class or function names</label>
                <p className="field-hint">Find classes and functions across the uploaded code.</p>
                </div>
                <div className="symbol-search-controls">
                  <input
                    id="symbol-query"
                    type="search"
                    value={symbolQuery}
                    onChange={(event) => setSymbolQuery(event.target.value)}
                    maxLength={100}
                    placeholder="e.g. process, User, create_"
                    disabled={isSearchingSymbols || isAskingRepository || isPlanningChange || isGeneratingTests || isAnalyzing || isLoadingDependencies || isLoadingArchitecture}
                  />
                  <select
                    aria-label="Symbol type"
                    value={symbolKind}
                    onChange={(event) => setSymbolKind(event.target.value)}
                    disabled={isSearchingSymbols || isAskingRepository || isPlanningChange || isGeneratingTests}
                  >
                    <option value="all">Classes and functions</option>
                    <option value="class">Classes only</option>
                    <option value="function">Functions only</option>
                  </select>
                  <button
                    className="upload-button secondary-button"
                    type="submit"
                    disabled={!symbolQuery.trim() || isSearchingSymbols || isAskingRepository || isPlanningChange || isGeneratingTests || isAnalyzing || isLoadingDependencies || isLoadingArchitecture}
                  >
                    {isSearchingSymbols ? 'Searching…' : 'Search symbols'}
                  </button>
                </div>
              </form>
              {symbolSearchError && <p className="error-message" role="alert">{symbolSearchError}</p>}
                </>}
                {activeTool === 'ask' && <>
              <form className="evidence-form" onSubmit={handleAskRepository}>
                <label className="field-label" htmlFor="repository-question">Ask about this repository</label>
                <p className="field-hint">Ask the local model. Answers include citations to the matching source code.</p>
                <textarea
                  id="repository-question"
                  value={repositoryQuestion}
                  onChange={(event) => setRepositoryQuestion(event.target.value)}
                  maxLength={500}
                  rows={3}
                  placeholder="e.g. Where is a user's password hashed?"
                  disabled={isAskingRepository || isPlanningChange || isGeneratingTests || isAnalyzing || isLoadingDependencies || isLoadingArchitecture}
                />
                <button
                  className="upload-button"
                  type="submit"
                  disabled={!repositoryQuestion.trim() || isAskingRepository || isPlanningChange || isGeneratingTests || isAnalyzing || isLoadingDependencies || isLoadingArchitecture}
                >
                  {isAskingRepository ? 'Asking local model…' : 'Ask with verified sources'}
                </button>
              </form>
              {questionError && <p className="error-message" role="alert">{questionError}</p>}
                </>}
                {activeTool === 'plan' && <>
              <form className="evidence-form planner-form" onSubmit={handlePlanChange}>
                <label className="field-label" htmlFor="change-request">Plan a repository change</label>
                <p className="field-hint">Build an evidence-backed impact plan with recommendations, risks, and next steps.</p>
                <textarea
                  id="change-request"
                  value={changeRequest}
                  onChange={(event) => setChangeRequest(event.target.value)}
                  maxLength={500}
                  rows={3}
                  placeholder="e.g. Plan adding Django REST Framework to this project"
                  disabled={isPlanningChange || isAskingRepository || isGeneratingTests || isAnalyzing || isLoadingDependencies || isLoadingArchitecture}
                />
                <button
                  className="upload-button secondary-button"
                  type="submit"
                  disabled={!changeRequest.trim() || isPlanningChange || isAskingRepository || isGeneratingTests || isAnalyzing || isLoadingDependencies || isLoadingArchitecture}
                >
                  {isPlanningChange ? 'Planning locally…' : 'Create change plan'}
                </button>
              </form>
              {planError && <p className="error-message" role="alert">{planError}</p>}
                </>}
                {activeTool === 'tests' && <>
              <form className="evidence-form planner-form" onSubmit={handleGenerateTests}>
                <label className="field-label" htmlFor="test-instruction">Generate unit tests</label>
                <p className="field-hint">Draft reviewable unittest files from matching source. Original files stay untouched.</p>
                <textarea
                  id="test-instruction"
                  value={testInstruction}
                  onChange={(event) => setTestInstruction(event.target.value)}
                  maxLength={500}
                  rows={3}
                  placeholder="e.g. Generate tests for the normalize_name function"
                  disabled={isGeneratingTests || isPlanningChange || isAskingRepository || isAnalyzing || isLoadingDependencies || isLoadingArchitecture}
                />
                <button
                  className="upload-button secondary-button"
                  type="submit"
                  disabled={!testInstruction.trim() || isGeneratingTests || isPlanningChange || isAskingRepository || isAnalyzing || isLoadingDependencies || isLoadingArchitecture}
                >
                  {isGeneratingTests ? 'Generating locally…' : 'Generate test files'}
                </button>
              </form>
              {testGenerationError && <p className="error-message" role="alert">{testGenerationError}</p>}
                </>}
                </div>
              </section>
              <div className="analysis-action">
                <div>
                  <p className="field-label">Explore Python structure</p>
                  <p className="field-hint">Inspect code, file dependencies, or a structural overview.</p>
                </div>
                <div className="analysis-buttons">
                  <button
                    className="upload-button"
                    type="button"
                    onClick={handleAnalyze}
                    disabled={isAnalyzing || isLoadingDependencies || isLoadingArchitecture || isSearchingSymbols || isAskingRepository || isPlanningChange || isGeneratingTests}
                  >
                    {isAnalyzing ? 'Analyzing…' : 'Analyze Python files'}
                  </button>
                  <button
                    className="upload-button secondary-button"
                    type="button"
                    onClick={handleLoadDependencies}
                    disabled={isAnalyzing || isLoadingDependencies || isLoadingArchitecture || isSearchingSymbols || isAskingRepository || isPlanningChange || isGeneratingTests}
                  >
                    {isLoadingDependencies ? 'Mapping imports…' : 'Show dependencies'}
                  </button>
                  <button
                    className="upload-button secondary-button"
                    type="button"
                    onClick={handleLoadArchitecture}
                    disabled={isAnalyzing || isLoadingDependencies || isLoadingArchitecture || isSearchingSymbols || isAskingRepository || isPlanningChange || isGeneratingTests}
                  >
                    {isLoadingArchitecture ? 'Building overview…' : 'Architecture overview'}
                  </button>
                </div>
              </div>
              <p className="upload-status" aria-live="polite">
                {isAnalyzing ? 'Reading Python syntax trees…' : isLoadingDependencies ? 'Resolving project imports…' : isLoadingArchitecture ? 'Summarizing repository structure…' : isSearchingSymbols ? 'Searching parsed symbols…' : isAskingRepository ? 'Retrieving sources and asking the local model…' : isPlanningChange ? 'Retrieving evidence and building a local change plan…' : isGeneratingTests ? 'Retrieving source and drafting test files locally…' : ''}
              </p>
              {analysisError && <p className="error-message" role="alert">{analysisError}</p>}
              {dependencyError && <p className="error-message" role="alert">{dependencyError}</p>}
              {architectureError && <p className="error-message" role="alert">{architectureError}</p>}
              </div>
            </>
          ) : (
            <>
              <div className="board-top">
                <span className="brace" aria-hidden="true">{'{ }'}</span>
                <p className="eyebrow">{isUploading ? 'Reading repository' : 'Ready when you are'}</p>
                <h2>{isUploading ? 'Preparing the file tree' : 'Start with a repository'}</h2>
                <p>{isUploading ? 'Checking the archive and collecting supported source files.' : 'Upload a ZIP to map its structure, find symbols, and ask questions against its code.'}</p>
              </div>
              {!isUploading && (
                <ol className="steps">
                  <li className="step"><span className="num">01</span><h3>Explore structure</h3><p>Files · symbols · imports</p></li>
                  <li className="step"><span className="num">02</span><h3>Ask with evidence</h3><p>Answers cite source code</p></li>
                  <li className="step"><span className="num">03</span><h3>Plan and review</h3><p>Changes and tests stay reviewable</p></li>
                </ol>
              )}
            </>
          )}
        </section>
          </div>
        ) : (
          <section className="result-page" aria-labelledby="result-page-title">
            <div className="result-page-head">
              <div>
                <p className="eyebrow">Repository workspace</p>
                <h2 id="result-page-title">
                  {activePage === 'analysis' ? 'Python analysis' : activePage === 'dependencies' ? 'File dependencies' : activePage === 'architecture' ? 'Architecture overview' : activePage === 'search' ? 'Symbol search' : activePage === 'qa' ? 'Repository answer' : activePage === 'plan' ? 'Change impact plan' : 'Generated tests'}
                </h2>
              </div>
            </div>
            {activePage === 'analysis' && analysis && <AnalysisResults analysis={analysis} />}
            {activePage === 'dependencies' && dependencyGraph && <DependencyResults graph={dependencyGraph} />}
            {activePage === 'architecture' && architecture && dependencyGraph && <ArchitectureResults overview={architecture} graph={dependencyGraph} onOpenFile={openFileInExplorer} />}
            {localMode && ['plan', 'tests'].includes(activePage) && <section className="page-loading"><h2>Coming soon</h2><p>This feature is not available in local dashboard mode yet.</p></section>}
            {['search', 'qa'].includes(activePage) && <RepositoryToolPage
              page={activePage}
              state={{
                symbolQuery, setSymbolQuery, symbolKind, setSymbolKind, symbolSearch, symbolSearchError,
                repositoryQuestion, setRepositoryQuestion, questionResult, questionError,
                changeRequest, setChangeRequest, upgradePlan, planError,
                testInstruction, setTestInstruction, generatedTests, testGenerationError,
                isSearchingSymbols, isAskingRepository, isPlanningChange, isGeneratingTests,
                isAnalyzing, isLoadingDependencies, isLoadingArchitecture,
              }}
              actions={{ search: handleSymbolSearch, ask: handleAskRepository, plan: handlePlanChange, tests: handleGenerateTests }}
            />}
            {activePage === 'analysis' && !analysis && <p className="page-loading" role="status">{isAnalyzing ? 'Parsing Python files…' : analysisError || 'No analysis is available yet.'}</p>}
            {activePage === 'dependencies' && !dependencyGraph && <p className="page-loading" role="status">{isLoadingDependencies ? 'Mapping imports…' : dependencyError || 'No dependency map is available yet.'}</p>}
            {activePage === 'architecture' && !architecture && <p className="page-loading" role="status">{isLoadingArchitecture ? 'Building the architecture overview…' : architectureError || 'No architecture overview is available yet.'}</p>}
          </section>
        )}
        </main>
        </div>
      </div>
    </div>
  );
}
