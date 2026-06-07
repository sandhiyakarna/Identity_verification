/**
 * StatusDisplay — Verification scoreboards (Green/Red UI)
 * Shows the final verification result with appropriate visual treatment.
 */
import React, { useEffect, useRef } from "react";
import AudioNode from "./AudioNode";

const RESULT_CONFIG = {
  APPROVED: {
    bg: "bg-vv-green/10",
    border: "border-vv-green",
    text: "text-vv-green-light",
    glow: "0 0 40px rgba(34, 197, 94, 0.25)",
    icon: "M9 12l2 2 4-4m6 2a9 9 0 11-18 0 9 9 0 0118 0z",
    label: "IDENTITY VERIFIED",
    sublabel: "Access Granted",
    pulse: "animate-pulse-green",
    audioTone: "success",
  },
  REJECTED: {
    bg: "bg-vv-red/10",
    border: "border-vv-red",
    text: "text-vv-red-light",
    glow: "0 0 40px rgba(239, 68, 68, 0.25)",
    icon: "M10 14l2-2m0 0l2-2m-2 2l-2-2m2 2l2 2m7-2a9 9 0 11-18 0 9 9 0 0118 0z",
    label: "IDENTITY MISMATCH",
    sublabel: "Access Denied",
    pulse: "animate-pulse-red",
    audioTone: "alert",
  },
  SPOOF_DETECTED: {
    bg: "bg-vv-red/10",
    border: "border-vv-red",
    text: "text-vv-red-light",
    glow: "0 0 40px rgba(239, 68, 68, 0.4)",
    icon: "M12 9v2m0 4h.01m-6.938 4h13.856c1.54 0 2.502-1.667 1.732-3L13.732 4c-.77-1.333-2.694-1.333-3.464 0L3.34 16c-.77 1.333.192 3 1.732 3z",
    label: "FAKE DETECTED",
    sublabel: "Presentation Attack Blocked",
    pulse: "animate-pulse-red",
    audioTone: "alert",
  },
  ALREADY_VOTED: {
    bg: "bg-vv-amber/10",
    border: "border-vv-amber",
    text: "text-vv-amber-light",
    glow: "0 0 30px rgba(217, 119, 6, 0.25)",
    icon: "M12 8v4m0 4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z",
    label: "ALREADY VOTED",
    sublabel: "Duplicate Vote Blocked",
    pulse: "animate-pulse-red",
    audioTone: "alert",
  },
  PENDING: {
    bg: "bg-slate-800/50",
    border: "border-slate-600",
    text: "text-slate-400",
    glow: "none",
    icon: "M12 8v4l3 3m6-3a9 9 0 11-18 0 9 9 0 0118 0z",
    label: "AWAITING VERIFICATION",
    sublabel: "Present ID and face to camera",
    pulse: "",
    audioTone: null,
  },
  PROCESSING: {
    bg: "bg-vv-blue/10",
    border: "border-vv-blue",
    text: "text-vv-blue-light",
    glow: "0 0 30px rgba(29, 78, 216, 0.2)",
    icon: null,
    label: "PROCESSING",
    sublabel: "Running verification pipeline…",
    pulse: "",
    audioTone: null,
  },
};

export default function StatusDisplay({
  result = "PENDING",
  livenessScore = 0,
  faceMatchScore = null,
  processingMs = null,
  ocrFields = null,
  reason = null,
  onReset,
}) {
  const config = RESULT_CONFIG[result] || RESULT_CONFIG.PENDING;
  const isTerminal = ["APPROVED", "REJECTED", "SPOOF_DETECTED", "ALREADY_VOTED"].includes(result);

  return (
    <div
      className={`rounded-xl border-2 ${config.bg} ${config.border} p-6 transition-all duration-500 animate-slide-up`}
      style={{ boxShadow: config.glow }}
    >
      {/* Audio feedback */}
      {config.audioTone && isTerminal && (
        <AudioNode tone={config.audioTone} autoPlay />
      )}

      {/* Status icon */}
      <div className="flex flex-col items-center text-center mb-4">
        <div className={`w-16 h-16 rounded-full flex items-center justify-center mb-3 ${config.bg} border-2 ${config.border} ${config.pulse}`}>
          {result === "PROCESSING" ? (
            <div className="w-7 h-7 border-2 border-vv-blue-light border-t-transparent rounded-full animate-spin" />
          ) : (
            <svg className={`w-8 h-8 ${config.text}`} fill="none" viewBox="0 0 24 24" stroke="currentColor">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d={config.icon} />
            </svg>
          )}
        </div>
        <h2 className={`text-xl font-bold font-mono tracking-wider ${config.text}`}>{config.label}</h2>
        <p className="text-slate-400 text-sm mt-1">{reason || config.sublabel}</p>
      </div>

      {/* Score grid */}
      {result !== "PENDING" && result !== "PROCESSING" && (
        <div className="grid grid-cols-2 gap-3 mb-4">
          <ScoreCard label="Liveness Score" value={Math.round(livenessScore)} max={100} threshold={50} unit="" />
          {faceMatchScore !== null && (
            <ScoreCard label="Face Match" value={Math.round(faceMatchScore * 100)} max={100} threshold={65} unit="%" />
          )}
          {processingMs !== null && (
            <ScoreCard label="Pipeline Time" value={processingMs} max={2500} threshold={null} unit="ms" invert />
          )}
        </div>
      )}

      {/* OCR fields summary */}
      {ocrFields && Object.keys(ocrFields).length > 0 && (
        <div className="border border-slate-700 rounded-lg p-3 mb-4 space-y-1.5">
          <p className="text-xs font-medium text-slate-400 mb-2">Document Fields</p>
          {Object.entries(ocrFields).map(([key, val]) => val && (
            <div key={key} className="flex justify-between text-xs">
              <span className="text-slate-500 capitalize">{key.replace("_", " ")}</span>
              <span className="text-slate-300 font-mono">{String(val)}</span>
            </div>
          ))}
        </div>
      )}

      {/* Reset button */}
      {isTerminal && onReset && (
        <button
          onClick={onReset}
          className="w-full bg-slate-700 hover:bg-slate-600 text-white text-sm font-medium py-2.5 rounded-lg transition-colors mt-2"
        >
          Next Voter
        </button>
      )}
    </div>
  );
}

function ScoreCard({ label, value, max, threshold, unit, invert = false }) {
  const pct = Math.min(100, (value / max) * 100);
  const passing = threshold === null ? true : invert ? value <= threshold : value >= threshold;
  const color = threshold === null ? "#3b82f6" : passing ? "#22c55e" : "#ef4444";

  return (
    <div className="bg-vv-surface-900 rounded-lg p-3">
      <p className="text-xs text-slate-500 mb-1">{label}</p>
      <p className="text-xl font-bold font-mono" style={{ color }}>
        {value}{unit}
      </p>
      <div className="h-1 bg-slate-700 rounded-full mt-2 overflow-hidden">
        <div
          className="h-full rounded-full transition-all duration-700"
          style={{ width: `${pct}%`, background: color }}
        />
      </div>
    </div>
  );
}
