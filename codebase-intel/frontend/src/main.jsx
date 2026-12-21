import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import App from './App.jsx';
import './style.css';
import './workbench.css';

const localMode = import.meta.env.VITE_LOCAL_MODE === '1';
let localToken = '';
if (localMode) {
  localToken = new URLSearchParams(window.location.hash.slice(1)).get('token') || '';
  window.history.replaceState(null, '', `${window.location.pathname}${window.location.search}`);
}
window.codebaseIntelLocal = { enabled: localMode, token: localToken };
if (localMode) {
  const nativeFetch = window.fetch.bind(window);
  window.fetch = (input, init = {}) => {
    const original = typeof input === 'string' ? input : input.url;
    const match = original.match(/\/repositories\/([^/]+)(?:\/(.*))?$/);
    let target = original;
    if (match) target = `/api/projects/${match[1]}${match[2] ? `/${match[2]}` : ''}`;
    const headers = new Headers(init.headers || (input instanceof Request ? input.headers : undefined));
    headers.set('X-Local-Token', localToken);
    return nativeFetch(target, { ...init, headers, credentials: 'omit' });
  };
}

createRoot(document.getElementById('root')).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
