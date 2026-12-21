import { useRef, useState } from "react";
import { ALLOWED_EXTENSIONS, MAX_FILE_SIZE_BYTES } from "../api/transcribe";
import { FileAudioIcon, UploadIcon } from "./Icons";

function formatBytes(bytes) {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

export default function AudioUploader({
  selectedFile,
  onFileSelect,
  onValidationError,
  disabled,
}) {
  const inputRef = useRef(null);
  const [isDragging, setIsDragging] = useState(false);

  const validateAndSelect = (file) => {
    if (!file) return;

    const ext = file.name.includes(".")
      ? "." + file.name.split(".").pop().toLowerCase()
      : "";

    if (!ALLOWED_EXTENSIONS.includes(ext)) {
      onValidationError(
        `Unsupported file format (${ext || "unknown"}). Allowed formats: ${ALLOWED_EXTENSIONS.join(", ")}.`
      );
      return;
    }

    if (file.size === 0) {
      onValidationError("The selected file is empty (0 bytes). Please choose a valid audio file.");
      return;
    }

    if (file.size > MAX_FILE_SIZE_BYTES) {
      onValidationError(
        `File is too large (${formatBytes(file.size)}). Maximum allowed size is 25 MB.`
      );
      return;
    }

    onFileSelect(file);
  };

  const handleDrop = (e) => {
    e.preventDefault();
    setIsDragging(false);
    if (disabled) return;
    const file = e.dataTransfer.files?.[0];
    validateAndSelect(file);
  };

  return (
    <div
      className={`dropzone ${isDragging ? "dropzone-active" : ""} ${
        disabled ? "dropzone-disabled" : ""
      }`}
      onDragOver={(e) => {
        e.preventDefault();
        if (!disabled) setIsDragging(true);
      }}
      onDragLeave={() => setIsDragging(false)}
      onDrop={handleDrop}
      onClick={() => !disabled && inputRef.current?.click()}
      role="button"
      tabIndex={0}
      onKeyDown={(e) => {
        if (!disabled && (e.key === "Enter" || e.key === " ")) {
          e.preventDefault();
          inputRef.current?.click();
        }
      }}
      aria-label="Upload audio file"
    >
      <input
        ref={inputRef}
        type="file"
        accept={ALLOWED_EXTENSIONS.join(",")}
        onChange={(e) => {
          validateAndSelect(e.target.files?.[0]);
          e.target.value = "";
        }}
        hidden
      />

      <div className="dropzone-icon-wrap">
        {selectedFile ? <FileAudioIcon className="icon-lg" /> : <UploadIcon className="icon-lg" />}
      </div>

      {selectedFile ? (
        <div className="dropzone-file-card">
          <p className="dropzone-filename">{selectedFile.name}</p>
          <span className="file-size-badge">{formatBytes(selectedFile.size)}</span>
          <p className="dropzone-meta">Click or drop another file to replace</p>
        </div>
      ) : (
        <div className="dropzone-prompt">
          <p className="dropzone-title">
            Drag &amp; drop an audio file here, or <span className="link-accent">browse</span>
          </p>
          <p className="dropzone-meta">Fast, accurate transcription powered by Whisper</p>
          <div className="format-pills">
            {["WAV", "MP3", "M4A", "OGG", "FLAC", "MP4"].map((fmt) => (
              <span key={fmt} className="format-pill">
                {fmt}
              </span>
            ))}
            <span className="format-pill format-pill-limit">Max 25 MB</span>
          </div>
        </div>
      )}
    </div>
  );
}
