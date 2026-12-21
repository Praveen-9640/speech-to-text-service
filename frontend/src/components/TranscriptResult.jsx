import { useState } from "react";
import { CheckIcon, CopyIcon, DownloadIcon } from "./Icons";

const LANGUAGE_NAMES = {
  en: "English",
  es: "Spanish",
  fr: "French",
  de: "German",
  it: "Italian",
  pt: "Portuguese",
  hi: "Hindi",
  ja: "Japanese",
  ko: "Korean",
  zh: "Chinese",
  ar: "Arabic",
  ru: "Russian",
};

function formatLanguage(code) {
  if (!code) return "Unknown";
  const lower = code.toLowerCase();
  const name = LANGUAGE_NAMES[lower];
  return name ? `${name} (${lower})` : lower.toUpperCase();
}

export default function TranscriptResult({ result, sourceName }) {
  const [copied, setCopied] = useState(false);

  if (!result) return null;

  const handleCopy = async () => {
    try {
      await navigator.clipboard.writeText(result.text || "");
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      // Fallback if clipboard API is unavailable
    }
  };

  const handleDownload = () => {
    const blob = new Blob([result.text || ""], { type: "text/plain;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const baseName = sourceName ? sourceName.replace(/\.[^.]+$/, "") : "transcript";

    const link = document.createElement("a");
    link.href = url;
    link.download = `${baseName}-transcript.txt`;
    document.body.appendChild(link);
    link.click();
    link.remove();
    URL.revokeObjectURL(url);
  };

  return (
    <section className="result-card" aria-live="polite">
      <div className="result-header">
        <div>
          <h2 className="result-title">Transcription Result</h2>
          <div className="result-badges">
            <span className="badge">
              Language: <strong>{formatLanguage(result.language)}</strong>
            </span>
            <span className="badge">
              Duration: <strong>{Number(result.duration_seconds).toFixed(2)}s</strong>
            </span>
          </div>
        </div>

        <div className="result-actions">
          <button
            type="button"
            className={`btn ${copied ? "btn-copied" : "btn-secondary"}`}
            onClick={handleCopy}
          >
            {copied ? <CheckIcon className="icon-sm" /> : <CopyIcon className="icon-sm" />}
            {copied ? "Copied!" : "Copy Text"}
          </button>
          <button type="button" className="btn btn-secondary" onClick={handleDownload}>
            <DownloadIcon className="icon-sm" />
            Download TXT
          </button>
        </div>
      </div>

      <div className="result-text-box">
        {result.text ? (
          <p className="result-text">{result.text}</p>
        ) : (
          <p className="result-empty">No speech detected in this audio clip.</p>
        )}
      </div>
    </section>
  );
}
