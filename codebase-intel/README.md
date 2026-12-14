# Codebase Intelligence

An agentic platform for understanding and safely evolving Python repositories.

## Current feature

- FastAPI backend with a `/health` endpoint and bounded ZIP repository ingestion.
- Vite + React frontend for ZIP upload, the nested repository file tree, Python source analysis, and a structural architecture overview.
- AST endpoint reports imports, classes, functions, likely entry-point signals, and syntax errors per Python file; a dependency endpoint maps imports between project files.
- ZIP uploads are capped at 10 MB, extracted content at 50 MB, and archives at 2,000 files.
- Extraction skips dependency folders, secret-like files, and non-text or non-UTF-8 files; uploads expire after three hours.

## Run locally (Windows)

Start the backend in one terminal from the project root. In PowerShell:

```powershell
cd backend
.\.venv\Scripts\fastapi.exe dev main.py
```

In Command Prompt, use the same folder with this command:

```cmd
cd backend
.venv\Scripts\fastapi.exe dev main.py
```

Start the frontend in a second terminal:

```powershell
cd frontend
npm run dev
```

Open <http://localhost:5173>. The backend health check is at <http://127.0.0.1:8000/health>.
The frontend defaults to `http://127.0.0.1:8000` for the API. Set `VITE_API_BASE_URL` in the frontend host environment when deployed; set `FRONTEND_ORIGINS` in the backend host environment to the deployed frontend origin.

## Upload a repository ZIP

Send the ZIP file as the raw request body to `POST /repositories/upload` with the content type `application/zip`. The response contains a random repository ID, flat accepted-file paths, and a nested `tree` of files and directories for the repository explorer. The React client can send a selected `File` directly as the `fetch` request body.

After uploading, analyze the Python source with `GET /repositories/{repository_id}/analysis`. Parsing uses Python's AST and never executes the uploaded code. Files over 2 MB or with syntax/encoding errors are reported in the response while other files are still analyzed.

Entry-point detection combines common filenames (`main.py`, `app.py`, and similar) with AST evidence such as a `__main__` guard or an imported FastAPI/Flask/Starlette app object. Filename matches are medium-confidence clues; AST launch and app-creation signals are high-confidence clues, not a guarantee of the actual deployment command.

Use `GET /repositories/{repository_id}/architecture` for a deterministic overview of Python file counts, top-level code areas, internal imports, likely entry points, and the most referenced files. It summarizes observed structure; it does not infer runtime behavior or use an LLM.

Use `GET /repositories/{repository_id}/dependencies` to see Python files as graph nodes and project-local imports as directed edges. Imports that do not resolve to another uploaded Python file are counted separately; this commonly includes Python standard-library and third-party packages. The frontend's **Show dependencies** button displays those file-to-file links.

PowerShell example:

```powershell
Invoke-RestMethod -Uri 'http://127.0.0.1:8000/repositories/upload' `
  -Method Post -ContentType 'application/zip' `
  -InFile 'C:\path\to\repository.zip'
```

