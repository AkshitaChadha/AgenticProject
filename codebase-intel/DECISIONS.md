# Decisions

- Use a monorepo with `backend/` and `frontend/`; start with a FastAPI health endpoint.
- Use Python 3.13.12: FastAPI, LangGraph, and Google's Gen AI SDK currently declare Python 3.13 support.
- Accept ZIP uploads as raw streamed request bodies; enforce the 10 MB cap during reads, then validate paths and the 50 MB / 2,000-file extraction limits before writing.
- Keep per-upload workspaces under a random ID and remove them after three hours; skip dependency caches, secrets, and non-text files.
- Return both flat accepted-file paths and a nested directory tree so the explorer can render validated extracted files directly.
- Use Vite + React for the static frontend; Node 22.16.0 meets Vite's current Node requirement. Pin the installed direct packages exactly in `frontend/package.json`.
- Read frontend CORS origins from `FRONTEND_ORIGINS`; default to the two local Vite addresses and configure the deployed origin through the host environment.
- For repository analysis, parse Python files with the standard-library AST, report per-file errors, and continue parsing valid files; skip individual Python files over 2 MB to bound memory use.
- Show AST results in the frontend per file, including imports, class/function names with line numbers, and expandable parse errors.
- Build a project-file dependency graph from AST imports; include all Python files as nodes, map resolvable internal imports to directed edges, and count imports that do not resolve inside the upload separately.
- Display dependency edges grouped by source file in the frontend, with target paths and import line numbers, so the relationships remain readable for larger uploads.
- Detect likely entry points using both conventional filenames and AST evidence (main guards and imported web-app constructors); label confidence because naming conventions are clues, not proof of the actual launch configuration.
- Generate the first architecture overview deterministically from Python file groups and resolved import links; label it as observed structure rather than runtime truth, and avoid adding an LLM dependency for this summary.
