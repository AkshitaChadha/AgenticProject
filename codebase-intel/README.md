# Codebase Intelligence

An agentic platform for understanding and safely evolving Python repositories.

## Current feature

- FastAPI backend with a `/health` endpoint and bounded ZIP repository ingestion.
- Vite + React frontend for ZIP upload and the nested repository file tree.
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

PowerShell example:

```powershell
Invoke-RestMethod -Uri 'http://127.0.0.1:8000/repositories/upload' `
  -Method Post -ContentType 'application/zip' `
  -InFile 'C:\path\to\repository.zip'
```

