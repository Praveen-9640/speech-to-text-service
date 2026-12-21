const RAW_API_URL = import.meta.env.VITE_API_URL || "/api";
export const API_BASE_URL = RAW_API_URL.replace(/\/+$/, "");

export const ALLOWED_EXTENSIONS = [".wav", ".mp3", ".m4a", ".ogg", ".flac", ".mp4"];
export const MAX_FILE_SIZE_BYTES = 25 * 1024 * 1024; // 25 MB

/**
 * Check backend health via GET /.
 */
export async function checkApiHealth() {
  const response = await fetch(`${API_BASE_URL}/`, {
    method: "GET",
  });

  if (!response.ok) {
    throw new Error(`API health check failed (${response.status})`);
  }

  return response.json();
}

/**
 * Send an audio File/Blob to POST /transcribe as multipart/form-data.
 * Returns { text, language, duration_seconds }.
 */
export async function transcribeAudioFile(file) {
  const formData = new FormData();
  formData.append("file", file, file.name || "audio.wav");

  let response;
  try {
    response = await fetch(`${API_BASE_URL}/transcribe`, {
      method: "POST",
      body: formData,
    });
  } catch {
    throw new Error(
      "Could not reach the transcription server. Make sure the FastAPI backend is running."
    );
  }

  if (!response.ok) {
    let detail = `Request failed with status ${response.status}.`;
    try {
      const errBody = await response.json();
      if (errBody?.detail) {
        detail = errBody.detail;
      }
    } catch {
      // Ignore JSON parse errors on non-JSON error responses
    }
    throw new Error(detail);
  }

  return response.json();
}

/**
 * Translate an already-generated transcript via POST /translate.
 * Returns { translated_text, source_language, target_language, provider }.
 */
export async function translateTranscript({ text, sourceLanguage, targetLanguage }) {
  let response;
  try {
    response = await fetch(`${API_BASE_URL}/translate`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
      },
      body: JSON.stringify({
        text,
        source_language: sourceLanguage,
        target_language: targetLanguage,
      }),
    });
  } catch {
    throw new Error(
      "Could not reach the translation server. Make sure the FastAPI backend is running."
    );
  }

  if (!response.ok) {
    let detail = `Translation failed with status ${response.status}.`;
    try {
      const errBody = await response.json();
      if (errBody?.detail) {
        detail = errBody.detail;
      }
    } catch {
      // Ignore JSON parse errors
    }
    throw new Error(detail);
  }

  return response.json();
}
