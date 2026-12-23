# Speech-to-Text Service

A full-stack speech-to-text and translation web application built with **FastAPI**, **OpenAI Whisper**, and **React + Vite**.

## Features

- **Audio Transcription**: Upload `.wav`, `.mp3`, `.m4a`, `.ogg`, `.flac`, or `.mp4` files (up to 25 MB) via drag-and-drop or file picker.
- **Microphone Recording**: Record audio directly in the browser (converted to 16 kHz mono WAV).
- **Language Detection**: Automatically detects the spoken language and returns audio duration.
- **Transcript Translation**: Translate generated transcripts into 11 languages (English, Telugu, Hindi, Tamil, Kannada, Malayalam, Spanish, French, German, Japanese, Chinese) using MyMemory.
- **Export**: Copy or download transcripts and translations as `.txt` files.

## Tech Stack

- **Backend**: Python 3.12, FastAPI, Uvicorn, OpenAI Whisper, PyTorch, FFmpeg
- **Frontend**: React 19, Vite 6
- **Testing**: Pytest, HTTPX
- **Deployment**: Render (Backend), Vercel (Frontend)

## Local Setup (Windows)

### Prerequisites

- Python 3.12
- Node.js 20+ and npm
- FFmpeg on `PATH`:
  ```powershell
  winget install Gyan.FFmpeg
  ```
  *(Restart your terminal after installing FFmpeg.)*

### 1. Backend

```powershell
python -m venv venv
venv\Scripts\activate
python -m pip install --upgrade pip
pip install "setuptools<81" wheel
pip install --no-build-isolation -r requirements.txt
uvicorn app.main:app --reload
```

Backend runs at `http://127.0.0.1:8000` (Swagger docs at `http://127.0.0.1:8000/docs`).

### 2. Frontend

Open a second terminal:

```powershell
cd frontend
npm install
npm run dev
```

Frontend runs at `http://127.0.0.1:5173`. In local development, Vite proxies `/api` requests to `http://127.0.0.1:8000`.

### 3. Backend Tests

```powershell
pip install -r requirements-dev.txt
pytest tests/ -v
```

## API Endpoints

- **`GET /`** — Health check
  ```json
  { "status": "ok", "message": "Whisper API is running" }
  ```
- **`POST /transcribe`** — Transcribes `multipart/form-data` `file` (max 25 MB)
  ```json
  {
    "text": "Hello, this is a speech to text verification test.",
    "language": "en",
    "duration_seconds": 4.0
  }
  ```
- **`POST /translate`** — Translates transcript text
  - Request: `{ "text": "...", "source_language": "en", "target_language": "te" }`
  - Response: `{ "translated_text": "...", "source_language": "en", "target_language": "te", "provider": "mymemory" }`

## Deployment

1. **GitHub**: Push the repository to your GitHub account (`venv/`, `frontend/node_modules/`, `frontend/dist/`, and `.env*` are gitignored).
2. **Render (Backend Web Service)**:
   - **Environment**: Python 3 (`.python-version` sets `3.12.10`)
   - **Build Command**:
     ```bash
     pip install --no-cache-dir "setuptools<81" wheel && pip install --no-cache-dir torch --index-url https://download.pytorch.org/whl/cpu && pip install --no-cache-dir --no-build-isolation -r requirements.txt && mkdir -p .bin && curl -L https://johnvansickle.com/ffmpeg/releases/ffmpeg-release-amd64-static.tar.xz | tar -xJ --strip-components=1 -C .bin --wildcards '*/ffmpeg'
     ```
   - **Start Command**:
     ```bash
     OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 PATH="$PWD/.bin:$PATH" uvicorn app.main:app --host 0.0.0.0 --port $PORT --workers 1
     ```
   - **Environment Variables**:
     - `WHISPER_MODEL=tiny` *(recommended for Render Free 512 MB RAM instances)*
     - `TORCH_NUM_THREADS=1`
     - `CORS_ORIGINS=https://<your-vercel-domain>.vercel.app`
3. **Vercel (Frontend)**:
   - **Framework Preset**: Vite
   - **Root Directory**: `frontend`
   - **Build Command**: `npm run build`
   - **Output Directory**: `dist`
   - **Environment Variable**: `VITE_API_URL=https://<your-render-service>.onrender.com`

## Attribution & License

Originally based on [dfbetaa/whisper-api](https://github.com/dfbetaa/whisper-api). Released under the MIT License — see [LICENSE](LICENSE) for details.
