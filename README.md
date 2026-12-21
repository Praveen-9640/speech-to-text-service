# Speech-to-Text Service (OpenAI Whisper + FastAPI + React)

A full-stack speech-to-text web application powered by [OpenAI Whisper](https://github.com/openai/whisper), a Python FastAPI backend, and a React + Vite frontend. Audio transcription runs locally on the backend using Whisper's `base` model, with automatic language detection and no external transcription API calls.

## Features

- **Audio File Upload**: Drag-and-drop or browse `.wav`, `.mp3`, `.m4a`, `.ogg`, `.flac`, and `.mp4` files (up to 25 MB).
- **Browser Microphone Recording**: Record directly in the browser with automatic conversion to 16 kHz mono WAV.
- **Automatic Language Detection**: Returns the detected language code alongside transcribed text and audio duration.
- **Export Tools**: One-click **Copy Text** and **Download TXT** for generated transcripts.
- **Input Validation & Error Handling**: Rejects unsupported formats, empty files, and oversized uploads (> 25 MB) with clear error messages.
- **Interactive API Docs**: Auto-generated OpenAPI/Swagger UI at `/docs`.

## Technology Stack

| Layer | Technology |
|-------|-----------|
| Backend | Python 3.12, FastAPI, Uvicorn |
| Speech Recognition | OpenAI Whisper (`base`), PyTorch, FFmpeg |
| Frontend | React 19, Vite 6 |
| Testing | Pytest, HTTPX |
| Deployment | Render (Backend), Vercel (Frontend), GitHub |

## Project Structure

```text
speech-to-text-service/
├── app/
│   ├── __init__.py
│   ├── main.py              # FastAPI app, CORS configuration, and endpoints
│   ├── models.py            # Pydantic response schema
│   └── transcriber.py       # Whisper model loading and inference
├── tests/
│   ├── __init__.py
│   └── test_api.py          # Pytest API test suite
├── frontend/
│   ├── .env.example         # Example Vite environment configuration
│   ├── index.html
│   ├── package.json
│   ├── vite.config.js       # Vite config with /api dev proxy
│   └── src/
│       ├── api/             # Fetch client using VITE_API_URL
│       ├── components/      # Uploader, mic recorder, transcript result, icons
│       ├── utils/           # Browser audio -> 16 kHz WAV encoder
│       ├── App.jsx
│       ├── App.css
│       ├── index.css
│       └── main.jsx
├── .python-version          # Pinned Python 3.12.10 for deployment
├── requirements.txt         # Pinned backend runtime dependencies
├── requirements-dev.txt     # Backend test dependencies
├── LICENSE
└── README.md
```

## Local Setup

### Prerequisites

- **Python 3.12** (tested with `3.12.10`)
- **Node.js 20+** and **npm**
- **FFmpeg** installed and available on your system `PATH` (on Windows: `winget install Gyan.FFmpeg`, then restart your terminal)

### 1. Local Backend Setup

From the repository root:

```powershell
# Create and activate virtual environment
python -m venv venv
venv\Scripts\activate          # Windows
# source venv/bin/activate     # macOS / Linux

# Upgrade pip and install build helpers required by openai-whisper==20240930
python -m pip install --upgrade pip
pip install "setuptools<81" wheel

# Install backend dependencies
pip install --no-build-isolation -r requirements.txt
```

### 2. Local Frontend Setup

```powershell
cd frontend
npm install
```

By default, `frontend/src/api/transcribe.js` uses `VITE_API_URL` and falls back to `/api`, which `frontend/vite.config.js` proxies to `http://127.0.0.1:8000` during local development.

### 3. Running Both Servers Locally

Open two terminals from the repository root:

**Terminal 1 — Backend (FastAPI + Whisper):**
```powershell
venv\Scripts\activate
uvicorn app.main:app --reload
```
Backend runs at `http://127.0.0.1:8000` (Swagger docs at `http://127.0.0.1:8000/docs`).

**Terminal 2 — Frontend (React + Vite):**
```powershell
cd frontend
npm run dev
```
Frontend runs at `http://127.0.0.1:5173`.

### Running Backend Tests

```powershell
pip install -r requirements-dev.txt
pytest tests/ -v
```

## Deployment

### 1. GitHub

Push your repository to your own GitHub repository (do not commit `venv/`, `frontend/node_modules/`, `frontend/dist/`, or `.env` files).

### 2. Backend on Render (Web Service)

Create a new **Web Service** on Render connected to your GitHub repository:

- **Environment:** Python 3 (`.python-version` sets `3.12.10`)
- **Root Directory:** *(leave blank / repo root)*
- **Build Command:**
  ```bash
  pip install "setuptools<81" wheel && pip install --no-build-isolation -r requirements.txt && mkdir -p .bin && curl -L https://johnvansickle.com/ffmpeg/releases/ffmpeg-release-amd64-static.tar.xz | tar -xJ --strip-components=1 -C .bin --wildcards '*/ffmpeg'
  ```
- **Start Command:**
  ```bash
  PATH="$PWD/.bin:$PATH" uvicorn app.main:app --host 0.0.0.0 --port $PORT
  ```
- **Environment Variables:**
  - `CORS_ORIGINS`: Your Vercel frontend URL, e.g. `https://your-app.vercel.app` (no trailing slash, no `*`).

### 3. Frontend on Vercel

Import the same GitHub repository into Vercel:

- **Framework Preset:** Vite
- **Root Directory:** `frontend`
- **Build Command:** `npm run build`
- **Output Directory:** `dist`
- **Environment Variables:**
  - `VITE_API_URL`: Your Render backend URL, e.g. `https://your-whisper-api.onrender.com` (no trailing slash).

## API Endpoints

### `GET /`
Health check endpoint.

```json
{
  "status": "ok",
  "message": "Whisper API is running"
}
```

### `POST /transcribe`
Accepts `multipart/form-data` with a `file` field (`.wav`, `.mp3`, `.m4a`, `.ogg`, `.flac`, `.mp4`, max 25 MB).

**Response (`200 OK`):**
```json
{
  "text": "Hello, this is a speech to text verification test.",
  "language": "en",
  "duration_seconds": 4.0
}
```

**Error Responses:**
- `400`: Missing filename, unsupported format, or empty file
- `413`: File exceeds 25 MB limit
- `500`: Transcription failure

## License

Released under the MIT License. See [LICENSE](LICENSE) for details.
