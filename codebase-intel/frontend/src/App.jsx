import { useState } from 'react';

const MAX_UPLOAD_BYTES = 10 * 1024 * 1024;
const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000').replace(/\/+$/, '');

function FileTree({ nodes }) {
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
              <FileTree nodes={node.children} />
            </details>
          ) : (
            <div className="tree-file" title={node.path}>
              <span className="file-mark" aria-hidden="true">
                {node.path.toLowerCase().endsWith('.py') || node.path.toLowerCase().endsWith('.pyi') ? 'PY' : '·'}
              </span>
              <span>{node.name}</span>
              <code>{node.path}</code>
            </div>
          )}
        </li>
      ))}
    </ul>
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
  if (analysis.files.length === 0) {
    return <p className="muted">No Python source files were found in this repository.</p>;
  }

  return (
    <section className="analysis-panel" aria-labelledby="analysis-title">
      <div className="analysis-heading">
        <div>
          <p className="eyebrow">STATIC SOURCE ANALYSIS</p>
          <h2 id="analysis-title">Python analysis</h2>
          <p className="muted">Parsed with AST. Repository code is not executed.</p>
        </div>
        <div className="summary-counts analysis-counts">
          <span><strong>{analysis.parsed_file_count}</strong> parsed</span>
          <span><strong>{analysis.file_count}</strong> Python files</span>
          <span className={analysis.error_count ? 'count-warning' : ''}>
            <strong>{analysis.error_count}</strong> file issues
          </span>
        </div>
      </div>

      <div className="entry-points">
        <div className="entry-points-heading">
          <h3>Likely entry points</h3>
          <span>{analysis.files.reduce((count, file) => count + file.entry_points.length, 0)} signals</span>
        </div>
        {analysis.files.some((file) => file.entry_points.length > 0) ? (
          <ul>
            {analysis.files.flatMap((file) => file.entry_points.map((entryPoint, index) => (
              <li key={`${file.path}:${entryPoint.kind}:${index}`}>
                <code>{file.path}</code>
                <span>{entryPoint.reason}{entryPoint.line ? ` (line ${entryPoint.line})` : ''}</span>
                <strong
                  className={`signal-label ${entryPoint.confidence === 'high' ? 'signal-strong' : 'signal-filename'}`}
                  title={entryPoint.confidence === 'high'
                    ? `${entryPoint.reason}. The code directly points to this file as an entry point; verify the project's launch configuration.`
                    : `${entryPoint.reason}. This filename is commonly used for entry points, but the name alone does not confirm that the project starts here.`}
                >
                  {entryPoint.confidence === 'high' ? 'Code indicates entry point' : 'Filename suggests entry point'}
                </strong>
              </li>
            )))}
          </ul>
        ) : (
          <p className="muted">No common entry-point signals found. This heuristic may miss custom launch patterns.</p>
        )}
      </div>

      <div className="analysis-files">
        {analysis.files.map((file) => (
          <details className="analysis-file" key={file.path} open={Boolean(file.error)}>
            <summary>
              <code>{file.path}</code>
              <span className={file.error ? 'file-status status-error' : 'file-status'}>
                {file.error ? 'Needs attention' : 'Parsed'}
              </span>
            </summary>
            {file.error ? (
              <p className="error-message analysis-error">
                {file.error_line ? `Line ${file.error_line}: ` : ''}{file.error}
              </p>
            ) : (
              <div className="symbols-grid">
                <SymbolList
                  title="Imports"
                  symbols={file.imports.map((item) => ({ name: item.module, line: item.line }))}
                />
                <SymbolList title="Classes" symbols={file.classes} />
                <SymbolList title="Functions" symbols={file.functions} />
                {!file.imports.length && !file.classes.length && !file.functions.length && (
                  <p className="muted">No imports, classes, or functions found.</p>
                )}
              </div>
            )}
          </details>
        ))}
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
          <span><strong>{graph.nodes.length}</strong> Python files</span>
          <span><strong>{graph.edges.length}</strong> internal links</span>
          <span><strong>{graph.unresolved_import_count}</strong> external or unmatched imports</span>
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

function ArchitectureResults({ overview }) {
  return (
    <section className="analysis-panel architecture-panel" aria-labelledby="architecture-title">
      <div className="analysis-heading">
        <div>
          <p className="eyebrow">REPOSITORY OVERVIEW</p>
          <h2 id="architecture-title">Architecture overview</h2>
          <p className="muted">A structural summary based on parsed files and imports.</p>
        </div>
        <div className="summary-counts analysis-counts">
          <span><strong>{overview.python_file_count}</strong> Python files</span>
          <span><strong>{overview.components.length}</strong> code areas</span>
          <span><strong>{overview.internal_import_count}</strong> internal imports</span>
        </div>
      </div>
      <p className="architecture-summary">{overview.summary}</p>
      <div className="architecture-columns">
        <div>
          <h3>Top-level code areas</h3>
          {overview.components.length ? (
            <ul className="architecture-components">
              {overview.components.map((component) => (
                <li key={component.name}>
                  <strong>{component.name}</strong>
                  <span>{component.parsed_file_count}/{component.file_count} parsed</span>
                  <small>{component.outgoing_imports} outgoing · {component.incoming_imports} incoming imports</small>
                </li>
              ))}
            </ul>
          ) : <p className="muted">No Python code areas found.</p>}
        </div>
        <div>
          <h3>Most referenced files</h3>
          {overview.most_referenced_files.length ? (
            <ul className="architecture-components referenced-files">
              {overview.most_referenced_files.map((file) => (
                <li key={file.path}>
                  <strong><code>{file.path}</code></strong>
                  <span>Referenced by {file.referenced_by_count} imports</span>
                </li>
              ))}
            </ul>
          ) : <p className="muted">No internal imports connect project files yet.</p>}
        </div>
      </div>
      <p className="field-hint">This overview describes observed structure; it does not prove the project's runtime architecture.</p>
    </section>
  );
}

export default function App() {
  const [selectedFile, setSelectedFile] = useState(null);
  const [repository, setRepository] = useState(null);
  const [analysis, setAnalysis] = useState(null);
  const [dependencyGraph, setDependencyGraph] = useState(null);
  const [architecture, setArchitecture] = useState(null);
  const [error, setError] = useState('');
  const [analysisError, setAnalysisError] = useState('');
  const [dependencyError, setDependencyError] = useState('');
  const [architectureError, setArchitectureError] = useState('');
  const [isUploading, setIsUploading] = useState(false);
  const [isAnalyzing, setIsAnalyzing] = useState(false);
  const [isLoadingDependencies, setIsLoadingDependencies] = useState(false);
  const [isLoadingArchitecture, setIsLoadingArchitecture] = useState(false);

  function handleFileChange(event) {
    const file = event.target.files?.[0] ?? null;
    setSelectedFile(null);
    setRepository(null);
    setAnalysis(null);
    setDependencyGraph(null);
    setArchitecture(null);
    setError('');
    setAnalysisError('');
    setDependencyError('');
    setArchitectureError('');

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
    setAnalysisError('');
    setDependencyError('');
    setArchitectureError('');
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
      const response = await fetch(
        `${API_BASE_URL}/repositories/${repository.repository_id}/architecture`,
      );
      const result = await response.json().catch(() => ({}));
      if (!response.ok) {
        throw new Error(result.detail || `Architecture overview failed (${response.status}).`);
      }
      setArchitecture(result);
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

  return (
    <main className="page-shell">
      <header className="page-header">
        <p className="eyebrow">CODEBASE INTELLIGENCE</p>
        <h1>Understand a repository before you change it.</h1>
        <p className="intro">
          Explore Python projects with evidence from their files and a clear review trail.
        </p>
      </header>

      <section className="workspace" aria-labelledby="workspace-title">
        <div className="upload-panel">
          <p className="eyebrow">WORKSPACE</p>
          <h2 id="workspace-title">Repository explorer</h2>
          <p className="muted">Upload a ZIP to see its supported files and folders.</p>

          <form onSubmit={handleUpload}>
            <label className="field-label" htmlFor="repository-zip">Repository ZIP</label>
            <input
              id="repository-zip"
              type="file"
              accept=".zip,application/zip,application/x-zip-compressed"
              onChange={handleFileChange}
              disabled={isUploading || isAnalyzing || isLoadingDependencies || isLoadingArchitecture}
            />
            <p className="field-hint">Maximum size: 10 MB. Secret files and binaries are skipped.</p>
            {selectedFile && (
              <p className="selected-file">
                Selected: {selectedFile.name} ({(selectedFile.size / (1024 * 1024)).toFixed(2)} MB)
              </p>
            )}
            <button className="upload-button" type="submit" disabled={!selectedFile || isUploading || isAnalyzing || isLoadingDependencies || isLoadingArchitecture}>
              {isUploading ? 'Uploading…' : 'Upload repository'}
            </button>
            <p className="upload-status" aria-live="polite">
              {isUploading ? 'Reading and checking repository files…' : ''}
            </p>
            {error && <p className="error-message" role="alert">{error}</p>}
          </form>
        </div>

        <section className="repository-panel" aria-label="Uploaded repository contents" aria-busy={isUploading}>
          {repository ? (
            <>
              <div className="repository-summary">
                <div>
                  <p className="eyebrow">UPLOADED REPOSITORY</p>
                  <h2>Repository {repository.repository_id.slice(0, 8)}</h2>
                </div>
                <div className="summary-counts">
                  <span><strong>{repository.file_count}</strong> files</span>
                  <span><strong>{repository.python_file_count}</strong> Python</span>
                </div>
              </div>
              <div className="tree-container">
                <FileTree nodes={repository.tree} />
              </div>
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
                    disabled={isAnalyzing || isLoadingDependencies || isLoadingArchitecture}
                  >
                    {isAnalyzing ? 'Analyzing…' : 'Analyze Python files'}
                  </button>
                  <button
                    className="upload-button secondary-button"
                    type="button"
                    onClick={handleLoadDependencies}
                    disabled={isAnalyzing || isLoadingDependencies || isLoadingArchitecture}
                  >
                    {isLoadingDependencies ? 'Mapping imports…' : 'Show dependencies'}
                  </button>
                  <button
                    className="upload-button secondary-button"
                    type="button"
                    onClick={handleLoadArchitecture}
                    disabled={isAnalyzing || isLoadingDependencies || isLoadingArchitecture}
                  >
                    {isLoadingArchitecture ? 'Building overview…' : 'Architecture overview'}
                  </button>
                </div>
              </div>
              <p className="upload-status" aria-live="polite">
                {isAnalyzing ? 'Reading Python syntax trees…' : isLoadingDependencies ? 'Resolving project imports…' : isLoadingArchitecture ? 'Summarizing repository structure…' : ''}
              </p>
              {analysisError && <p className="error-message" role="alert">{analysisError}</p>}
              {dependencyError && <p className="error-message" role="alert">{dependencyError}</p>}
              {architectureError && <p className="error-message" role="alert">{architectureError}</p>}
            </>
          ) : (
            <div className="empty-state" aria-label="No repository loaded">
              <span className="empty-icon" aria-hidden="true">⌘</span>
              <p>{isUploading ? 'Inspecting repository…' : 'No repository loaded'}</p>
            </div>
          )}
        </section>
      </section>
      {analysis && <AnalysisResults analysis={analysis} />}
      {dependencyGraph && <DependencyResults graph={dependencyGraph} />}
      {architecture && <ArchitectureResults overview={architecture} />}
    </main>
  );
}
