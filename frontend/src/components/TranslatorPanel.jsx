import { useEffect, useState } from "react";
import { translateTranscript } from "../api/transcribe";
import { CheckIcon, CopyIcon, DownloadIcon } from "./Icons";

const TARGET_LANGUAGES = [
  { code: "en", label: "English" },
  { code: "te", label: "Telugu" },
  { code: "hi", label: "Hindi" },
  { code: "ta", label: "Tamil" },
  { code: "kn", label: "Kannada" },
  { code: "ml", label: "Malayalam" },
  { code: "es", label: "Spanish" },
  { code: "fr", label: "French" },
  { code: "de", label: "German" },
  { code: "ja", label: "Japanese" },
  { code: "zh", label: "Chinese" },
];

function getLanguageLabel(code) {
  if (!code) return "Unknown";
  const match = TARGET_LANGUAGES.find(
    (item) => item.code.toLowerCase() === code.toLowerCase()
  );
  return match ? `${match.label} (${match.code})` : code.toUpperCase();
}

export default function TranslatorPanel({ result, sourceName }) {
  const [targetLang, setTargetLang] = useState("te");
  const [translated, setTranslated] = useState(null);
  const [isTranslating, setIsTranslating] = useState(false);
  const [error, setError] = useState("");
  const [copied, setCopied] = useState(false);

  useEffect(() => {
    setTranslated(null);
    setError("");
    setCopied(false);
    if (result?.language?.toLowerCase() === "te") {
      setTargetLang("en");
    }
  }, [result]);

  if (!result || !result.text) return null;

  const handleTranslate = async () => {
    if (isTranslating) return;
    setError("");
    setIsTranslating(true);

    try {
      const data = await translateTranscript({
        text: result.text,
        sourceLanguage: result.language || "en",
        targetLanguage: targetLang,
      });
      setTranslated(data);
    } catch (err) {
      setTranslated(null);
      setError(err.message || "Translation failed.");
    } finally {
      setIsTranslating(false);
    }
  };

  const handleCopy = async () => {
    if (!translated?.translated_text) return;
    try {
      await navigator.clipboard.writeText(translated.translated_text);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      // Ignore clipboard failure
    }
  };

  const handleDownload = () => {
    if (!translated?.translated_text) return;
    const blob = new Blob([translated.translated_text], {
      type: "text/plain;charset=utf-8",
    });
    const url = URL.createObjectURL(blob);
    const baseName = sourceName ? sourceName.replace(/\.[^.]+$/, "") : "transcript";

    const link = document.createElement("a");
    link.href = url;
    link.download = `${baseName}-${translated.target_language}.txt`;
    document.body.appendChild(link);
    link.click();
    link.remove();
    URL.revokeObjectURL(url);
  };

  return (
    <section className="result-card" aria-label="Translator">
      <div className="result-header">
        <div>
          <h2 className="result-title">Translator</h2>
          <div className="result-badges">
            <span className="badge">
              Source: <strong>{getLanguageLabel(result.language)}</strong>
            </span>
            <span className="badge">
              Target: <strong>{getLanguageLabel(targetLang)}</strong>
            </span>
          </div>
        </div>

        <div className="translator-controls">
          <label htmlFor="target-language-select" className="sr-only">
            Target Language
          </label>
          <select
            id="target-language-select"
            className="select-input"
            value={targetLang}
            onChange={(e) => setTargetLang(e.target.value)}
            disabled={isTranslating}
          >
            {TARGET_LANGUAGES.map((lang) => (
              <option key={lang.code} value={lang.code}>
                {lang.label}
              </option>
            ))}
          </select>

          <button
            type="button"
            className="btn btn-primary btn-translate"
            onClick={handleTranslate}
            disabled={isTranslating}
          >
            {isTranslating ? (
              <>
                <span className="spinner" aria-hidden="true" />
                Translating...
              </>
            ) : (
              "Translate"
            )}
          </button>
        </div>
      </div>

      {error && (
        <div className="alert-error" role="alert">
          <strong>Translation Error:</strong> {error}
        </div>
      )}

      {translated && (
        <div className="translated-output">
          <div className="translated-toolbar">
            <span className="translated-meta">
              {getLanguageLabel(translated.source_language)} &rarr;{" "}
              {getLanguageLabel(translated.target_language)}
            </span>
            <div className="result-actions">
              <button
                type="button"
                className={`btn ${copied ? "btn-copied" : "btn-secondary"}`}
                onClick={handleCopy}
              >
                {copied ? (
                  <CheckIcon className="icon-sm" />
                ) : (
                  <CopyIcon className="icon-sm" />
                )}
                {copied ? "Copied!" : "Copy Text"}
              </button>
              <button
                type="button"
                className="btn btn-secondary"
                onClick={handleDownload}
              >
                <DownloadIcon className="icon-sm" />
                Download TXT
              </button>
            </div>
          </div>

          <div className="result-text-box">
            <p className="result-text">{translated.translated_text}</p>
          </div>
        </div>
      )}
    </section>
  );
}
