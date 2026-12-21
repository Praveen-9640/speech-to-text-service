import { useEffect, useRef, useState } from "react";
import { convertBlobToWavFile } from "../utils/wavEncoder";
import { MicIcon, StopIcon } from "./Icons";

function formatTimer(seconds) {
  const mins = String(Math.floor(seconds / 60)).padStart(2, "0");
  const secs = String(seconds % 60).padStart(2, "0");
  return `${mins}:${secs}`;
}

export default function MicRecorder({ onRecordingComplete, onError, disabled }) {
  const [isRecording, setIsRecording] = useState(false);
  const [isProcessing, setIsProcessing] = useState(false);
  const [elapsed, setElapsed] = useState(0);

  const mediaRecorderRef = useRef(null);
  const streamRef = useRef(null);
  const chunksRef = useRef([]);
  const timerRef = useRef(null);
  const startTimeRef = useRef(null);

  const stopTimer = () => {
    if (timerRef.current !== null) {
      clearInterval(timerRef.current);
      timerRef.current = null;
    }
    startTimeRef.current = null;
  };

  useEffect(() => {
    const syncElapsed = () => {
      if (startTimeRef.current !== null) {
        const secs = Math.max(
          0,
          Math.floor((performance.now() - startTimeRef.current) / 1000)
        );
        setElapsed(secs);
      }
    };

    document.addEventListener("visibilitychange", syncElapsed);
    return () => {
      document.removeEventListener("visibilitychange", syncElapsed);
      stopTimer();
      if (streamRef.current) {
        streamRef.current.getTracks().forEach((track) => track.stop());
      }
    };
  }, []);

  const startRecording = async () => {
    if (isRecording || isProcessing) return;

    if (!navigator.mediaDevices?.getUserMedia) {
      onError("Microphone recording is not supported in this browser.");
      return;
    }

    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      streamRef.current = stream;
      chunksRef.current = [];

      const recorder = new MediaRecorder(stream);
      mediaRecorderRef.current = recorder;

      recorder.ondataavailable = (event) => {
        if (event.data.size > 0) {
          chunksRef.current.push(event.data);
        }
      };

      recorder.onstop = async () => {
        stopTimer();
        setElapsed(0);
        stream.getTracks().forEach((track) => track.stop());
        setIsRecording(false);
        setIsProcessing(true);

        try {
          const rawBlob = new Blob(chunksRef.current, {
            type: recorder.mimeType || "audio/webm",
          });
          const stamp = new Date().toISOString().replace(/[:.]/g, "-").slice(0, 19);
          const wavFile = await convertBlobToWavFile(rawBlob, `recording-${stamp}.wav`);
          onRecordingComplete(wavFile);
        } catch (err) {
          onError(`Failed to process recorded audio: ${err.message}`);
        } finally {
          setIsProcessing(false);
        }
      };

      stopTimer();
      setElapsed(0);
      recorder.start();
      startTimeRef.current = performance.now();
      setIsRecording(true);

      timerRef.current = setInterval(() => {
        if (startTimeRef.current !== null) {
          const secs = Math.max(
            0,
            Math.floor((performance.now() - startTimeRef.current) / 1000)
          );
          setElapsed(secs);
        }
      }, 250);
    } catch (err) {
      stopTimer();
      setElapsed(0);
      if (err.name === "NotAllowedError" || err.name === "PermissionDeniedError") {
        onError("Microphone access was denied. Please allow microphone permission in your browser.");
      } else {
        onError(`Could not start microphone recording: ${err.message}`);
      }
    }
  };

  const stopRecording = () => {
    stopTimer();
    if (mediaRecorderRef.current && mediaRecorderRef.current.state !== "inactive") {
      mediaRecorderRef.current.stop();
    }
  };

  return (
    <div className={`mic-bar ${isRecording ? "mic-bar-recording" : ""}`}>
      <div className="mic-info">
        <span className={`mic-dot ${isRecording ? "mic-dot-live" : ""}`} />
        <div>
          <p className="mic-title">
            {isRecording ? (
              <>
                Recording live
                <span className="mic-timer">{formatTimer(elapsed)}</span>
              </>
            ) : isProcessing ? (
              "Preparing WAV recording..."
            ) : (
              "Or record directly from your microphone"
            )}
          </p>
          <p className="mic-subtitle">
            {isRecording
              ? "Click Stop Recording when finished to load the audio"
              : "Captured audio is converted to 16 kHz WAV for Whisper"}
          </p>
        </div>
      </div>

      {isRecording ? (
        <button
          type="button"
          className="btn btn-danger"
          onClick={stopRecording}
        >
          <StopIcon className="icon-sm" />
          Stop Recording
        </button>
      ) : (
        <button
          type="button"
          className="btn btn-mic"
          onClick={startRecording}
          disabled={disabled || isProcessing}
        >
          <MicIcon className="icon-sm" />
          {isProcessing ? "Processing..." : "Record Audio"}
        </button>
      )}
    </div>
  );
}
