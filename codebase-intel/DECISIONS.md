# Decisions

- Use a monorepo with `backend/` and `frontend/`; start with a FastAPI health endpoint.
- Use Python 3.13.12: FastAPI, LangGraph, and Google's Gen AI SDK currently declare Python 3.13 support.
- Accept ZIP uploads as raw streamed request bodies; enforce the 10 MB cap during reads, then validate paths and the 50 MB / 2,000-file extraction limits before writing.
- Keep per-upload workspaces under a random ID and remove them after three hours; skip dependency caches, secrets, and non-text files.
- Return both flat accepted-file paths and a nested directory tree so the explorer can render validated extracted files directly.
- Use Vite + React for the static frontend; Node 22.16.0 meets Vite's current Node requirement. Pin the installed direct packages exactly in `frontend/package.json`.
- Read frontend CORS origins from `FRONTEND_ORIGINS`; default to the two local Vite addresses and configure the deployed origin through the host environment.
