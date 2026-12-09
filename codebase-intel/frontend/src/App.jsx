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

export default function App() {
  const [selectedFile, setSelectedFile] = useState(null);
  const [repository, setRepository] = useState(null);
  const [error, setError] = useState('');
  const [isUploading, setIsUploading] = useState(false);

  function handleFileChange(event) {
    const file = event.target.files?.[0] ?? null;
    setSelectedFile(null);
    setRepository(null);
    setError('');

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
              disabled={isUploading}
            />
            <p className="field-hint">Maximum size: 10 MB. Secret files and binaries are skipped.</p>
            {selectedFile && (
              <p className="selected-file">
                Selected: {selectedFile.name} ({(selectedFile.size / (1024 * 1024)).toFixed(2)} MB)
              </p>
            )}
            <button className="upload-button" type="submit" disabled={!selectedFile || isUploading}>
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
            </>
          ) : (
            <div className="empty-state" aria-label="No repository loaded">
              <span className="empty-icon" aria-hidden="true">⌘</span>
              <p>{isUploading ? 'Inspecting repository…' : 'No repository loaded'}</p>
            </div>
          )}
        </section>
      </section>
    </main>
  );
}
