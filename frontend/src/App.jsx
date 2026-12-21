import { useEffect, useMemo, useState } from "react";
import { checkApiHealth, transcribeAudioFile } from "./api/transcribe";
import AudioUploader from "./components/AudioUploader";
import MicRecorder from "./components/MicRecorder";
import TranscriptResult from "./components/TranscriptResult";
import TranslatorPanel from "./components/TranslatorPanel";
import { SparklesIcon } from "./components/Icons";
import "./App.css";

export default function App() {
  const [selectedFile, setSelectedFile] = useState(null);
  const [result, setResult] = useState(null);
  const [isTranscribing, setIsTranscribing] = useState(false);
  const [error, setError] = useState("");
  const [apiStatus, setApiStatus] = useState("checking"); // checking | online | offline

  useEffect(() => {
    let active = true;
    checkApiHealth()
      .then(() => {
        if (active) setApiStatus("online");
      })
      .catch(() => {
        if (active) setApiStatus("offline");
      });
    return () => {
      active = false;
    };
  }, []);

  const audioPreviewUrl = useMemo(() => {
    if (!selectedFile) return null;
    return URL.createObjectURL(selectedFile);
  }, [selectedFile]);

  useEffect(() => {
    return () => {
      if (audioPreviewUrl) URL.revokeObjectURL(audioPreviewUrl);
    };
  }, [audioPreviewUrl]);

  const handleFileReady = (file) => {
    setSelectedFile(file);
    setError("");
    setResult(null);
  };

  const handleTranscribe = async () => {
    if (!selectedFile || isTranscribing) return;
    setError("");
    setIsTranscribing(true);

    try {
      const data = await transcribeAudioFile(selectedFile);
      setResult(data);
      setApiStatus("online");
    } catch (err) {
      setError(err.message || "An unexpected error occurred during transcription.");
    } finally {
      setIsTranscribing(false);
    }
  };

  const handleClear = () => {
    setSelectedFile(null);
    setResult(null);
    setError("");
  };

  return (
    <div className="page">
      <header className="header">
        <div className="header-inner">
          <div className="brand">
            <span className="brand-badge">Whisper</span>
            <h1 className="brand-title">Speech-to-Text Service</h1>
          </div>
          <div className={`status-pill status-${apiStatus}`}>
            <span className="status-dot" />
            <span>
              {apiStatus === "online"
                ? "API Connected"
                : apiStatus === "offline"
                ? "API Unreachable"
                : "Checking API..."}
            </span>
          </div>
        </div>
      </header>

      <main className="container">
        <section className="hero">
          <h2 className="hero-title">Transcribe Audio with OpenAI Whisper</h2>
          <p className="hero-subtitle">
            Upload an audio file or record from your microphone to generate accurate
            speech-to-text transcripts with automatic language detection.
          </p>
        </section>

        <section className="card">
          <AudioUploader
            selectedFile={selectedFile}
            onFileSelect={handleFileReady}
            onValidationError={(msg) => setError(msg)}
            disabled={isTranscribing}
          />

          <MicRecorder
            onRecordingComplete={handleFileReady}
            onError={(msg) => setError(msg)}
            disabled={isTranscribing}
          />

          {audioPreviewUrl && (
            <div className="preview-box">
              <span className="preview-label">Audio Preview</span>
              <audio controls src={audioPreviewUrl} className="audio-player" />
            </div>
          )}

          {error && (
            <div className="alert-error" role="alert">
              <strong>Error:</strong> {error}
            </div>
          )}

          <div className="action-row">
            <button
              type="button"
              className="btn btn-primary"
              onClick={handleTranscribe}
              disabled={!selectedFile || isTranscribing}
            >
              {isTranscribing ? (
                <>
                  <span className="spinner" aria-hidden="true" />
                  Transcribing audio...
                </>
              ) : (
                <>
                  <SparklesIcon className="icon-sm" />
                  Transcribe
                </>
              )}
            </button>

            {(selectedFile || result) && !isTranscribing && (
              <button type="button" className="btn btn-ghost" onClick={handleClear}>
                Clear
              </button>
            )}
          </div>
        </section>

        <TranscriptResult result={result} sourceName={selectedFile?.name} />
        <TranslatorPanel result={result} sourceName={selectedFile?.name} />
      </main>

      <footer className="footer">
        <p>Powered by FastAPI &amp; OpenAI Whisper &middot; Max 25 MB per file</p>
      </footer>
    </div>
  );
}
