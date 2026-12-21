# Codebase Intelligence

**Inspect local codebases, map static imports, and ask evidence-backed questions with a local Ollama model.**
**Your project files are read-only; analysis and AI stay on your computer.**

![Repository dashboard screenshot](docs/dashboard.png)

Terminal walkthrough GIF: planned recording of the install, analyze, ask, and dashboard flow (`docs/demo.gif`).

## Quick Start

Install Python 3.13, install and start [Ollama](https://ollama.com/download), then pull a local model:

```powershell
ollama pull qwen2.5-coder:1.5b
pipx install git+https://github.com/AkshitaChadha/AgenticProject.git
codebase-intel doctor
cd C:\path\to\your\project
codebase-intel analyze .
codebase-intel ask "Where are users authenticated?"
```

After analysis, an interactive terminal asks whether to open the dashboard. Use `--ui` to open it directly or `--no-ui` to skip it. Analysis is cached in `.codebase-intel/`; add that folder to your project’s `.gitignore`.

For each new project, open its folder in a terminal and run `codebase-intel analyze .`. The CLI uses the current folder; there is no need to copy the project into this repository or start a separate backend.

```powershell
codebase-intel analyze . --format mermaid
codebase-intel analyze . --format dot
codebase-intel analyze . --json --no-ui
codebase-intel plan "Add pagination to the API" --path .
codebase-intel serve .
```

`doctor` checks the current Python runtime and the selected local Ollama model. If the model is missing, it prints the `ollama pull <model>` command and never downloads it automatically. `ask` and `plan` show evidence and citation progress in the terminal. The dashboard server binds to `127.0.0.1`, requires a per-run token for API requests, and opens directly to the analyzed project.

## Privacy

Everything runs on your computer. Your code is never sent anywhere. The CLI reads source files without executing them and does not modify them outside its `.codebase-intel/` cache. Ollama is a separate local install; the tool never downloads a model automatically.

## Honest limits

- Answers depend on the local model and can be wrong.
- Citations are checked against the source file and line range, but passing verification is not proof that an answer is correct.
- Graphs show static imports only and do not prove the runtime architecture.

## Evaluation

Citation accuracy results: _placeholder — evaluate against a reviewed question and citation set before publishing a score._

An agentic platform for understanding and safely evolving Python repositories.

## Current feature

- FastAPI backend with a `/health` endpoint and bounded ZIP repository ingestion.
- Vite + React frontend for ZIP upload, the nested repository file tree, Python source analysis, and a structural architecture overview.
- AST endpoint reports imports, classes, functions, likely entry-point signals, and syntax errors per Python file; a dependency endpoint maps imports between project files.
- Symbol search finds class and function names case-insensitively and returns source file paths and line numbers.
- Evidence retrieval finds relevant Python source snippets, verifies each file/line citation, and returns an explicit no-evidence result when nothing matches.
- Repository Q&A asks a locally running Ollama model using retrieved snippets and returns only citations that map to verified source lines.
- The upgrade planner uses a LangGraph workflow to retrieve repository evidence, draft a local change plan, and verify citations; it separates findings, recommendations, and assumptions without editing files.
- Test generation uses a local LangGraph workflow to draft small `unittest` files from verified code snippets, validate their syntax and citations, and save them separately from source files.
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

Search parsed class and function names with `GET /repositories/{repository_id}/symbols?q=User&kind=all`. The `q` query is a case-insensitive substring (1–100 characters); `kind` can be `all`, `class`, or `function`. Results include the symbol kind, relative file path, and definition line.

Retrieve potential evidence with `POST /repositories/{repository_id}/evidence` and JSON body `{"question":"Where is the password hashed?"}`. This first retrieval step uses case-insensitive code keywords and returns verified source snippets with paths and line ranges. It does not generate an answer; if there are no matching snippets, it explicitly says not to answer from unsupported assumptions.

Ask a repository question with `POST /repositories/{repository_id}/questions` and JSON body `{"question":"Where is the password hashed?"}`. The backend retrieves and verifies at most eight short snippets, sends only those snippets (not the full repository) to the local Ollama service at `127.0.0.1`, and verifies the returned source IDs against the files again before returning citations. It returns an insufficient-evidence answer without calling the model when no snippets match. The backend is hard-coded to loopback and does not inherit proxy settings, so Q&A source snippets are not sent to a hosted model.

Plan a proposed change with `POST /repositories/{repository_id}/plans` and JSON body `{"change_request":"Plan adding Django REST Framework to this project"}`. A LangGraph workflow retrieves up to eight source snippets, asks the local Ollama model for a structured impact plan, then verifies citation IDs against the files. The response keeps verified findings separate from recommendations and assumptions, includes an ordered roadmap, and records workflow activity. It is read-only and returns an insufficient-evidence response without calling Ollama if no code matches. LangSmith tracing is explicitly disabled so graph inputs and outputs are not uploaded to an observability service.

Generate test files with `POST /repositories/{repository_id}/tests/generate` and JSON body `{"instruction":"Generate tests for the normalize_name function"}`. The local model receives up to eight verified snippets; generated files must use safe `test_*.py` names, fit the size limits, parse as Python, and cite verified source IDs. Valid files are stored under a random `generated-tests/<run_id>/` folder and returned for review. This step only generates files; Docker execution is a separate step.

To enable local Q&A on Windows, install Ollama from its official download page, start the Ollama app, and download a model that fits your computer. Then copy `backend/.env.example` to `backend/.env` and set `OLLAMA_MODEL` to the model tag you downloaded. Do not use a `:cloud` model tag. Ollama downloads the model files from its model registry; repository questions and snippets are sent to your local Ollama process only.

PowerShell example:

```powershell
Invoke-RestMethod -Uri 'http://127.0.0.1:8000/repositories/upload' `
  -Method Post -ContentType 'application/zip' `
  -InFile 'C:\path\to\repository.zip'
```

