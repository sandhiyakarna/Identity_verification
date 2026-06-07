/**
 * Verification — Main processing layout
 * Orchestrates LiveCamera + IdUpload + StatusDisplay + WebSocket pipeline.
 */
import React, { useState, useRef, useCallback, useEffect } from "react";
import { useWebSocket, WS_STATE } from "../hooks/useWebSocket";
import LiveCamera from "../components/LiveCamera";
import IdUpload from "../components/IdUpload";
import StatusDisplay from "../components/StatusDisplay";
import { AuthContext } from "../App";

const MODES = [
  { value: "ELECTION", label: "Election Verification", icon: "M9 5H7a2 2 0 00-2 2v12a2 2 0 002 2h10a2 2 0 002-2V7a2 2 0 00-2-2h-2M9 5a2 2 0 002 2h2a2 2 0 002-2M9 5a2 2 0 012-2h2a2 2 0 012 2" },
  { value: "KYC", label: "KYC / Bank Onboarding", icon: "M3 10h18M7 15h1m4 0h1m-7 4h12a3 3 0 003-3V8a3 3 0 00-3-3H6a3 3 0 00-3 3v8a3 3 0 003 3z" },
  { value: "ACCESS", label: "Access Control", icon: "M15 7a2 2 0 012 2m4 0a6 6 0 01-7.743 5.743L11 17H9v2H7v2H4a1 1 0 01-1-1v-2.586a1 1 0 01.293-.707l5.964-5.964A6 6 0 1121 9z" },
];

export default function Verification() {
  const { operator, token } = React.useContext(AuthContext);

  const [mode, setMode] = useState("ELECTION");
  const [result, setResult] = useState("PENDING");
  const [livenessScore, setLivenessScore] = useState(0);
  const [textureScore, setTextureScore] = useState(0);
  const [depthScore, setDepthScore] = useState(0);
  const [isLive, setIsLive] = useState(false);
  const [faceMatchScore, setFaceMatchScore] = useState(null);
  const [processingMs, setProcessingMs] = useState(null);
  const [ocrData, setOcrData] = useState(null);
  const [reason, setReason] = useState(null);
  const [isProcessing, setIsProcessing] = useState(false);
  const [isDocProcessing, setIsDocProcessing] = useState(false);
  const [framesAnalyzed, setFramesAnalyzed] = useState(0);
  const [documentReady, setDocumentReady] = useState(false);
  const [sessionId] = useState(() => crypto.randomUUID());

  const cameraRef = useRef(null);

  // ── WebSocket message handler ────────────────────────────────────────────

  const handleMessage = useCallback((msg) => {
    switch (msg.type) {
      case "LIVENESS_UPDATE":
        setLivenessScore(msg.liveness_score ?? 0);
        setTextureScore(msg.texture_score ?? 0);
        setDepthScore(msg.depth_score ?? 0);
        setIsLive(msg.is_live ?? false);
        setFramesAnalyzed(msg.frames_analyzed ?? 0);
        break;

      case "OCR_RESULT":
        setIsDocProcessing(false);
        setDocumentReady(msg.face_photo_extracted || msg.fields_detected?.length > 0);
        setOcrData({
          documentType: msg.document_type,
          fieldsDetected: msg.fields_detected,
          confidence: msg.confidence,
        });
        break;

      case "VERIFICATION_RESULT":
        setIsProcessing(false);
        setResult(msg.result);
        setFaceMatchScore(msg.face_match_score ?? null);
        setProcessingMs(msg.processing_ms ?? null);
        setReason(msg.reason ?? null);
        break;

      case "ERROR":
        setIsProcessing(false);
        setIsDocProcessing(false);
        setResult("REJECTED");
        setReason(msg.message || "Pipeline error");
        break;

      default:
        break;
    }
  }, []);

  const {
    wsState,
    reconnectAttempts,
    sendDocument,
    sendVerify,
    sendFrame,
    isConnected,
  } = useWebSocket({
    stationId: operator?.station_id || "STATION_001",
    mode,
    sessionId,
    onMessage: handleMessage,
    autoConnect: true,
  });

  // ── Frame streaming ──────────────────────────────────────────────────────
  const handleFrame = useCallback((base64Frame) => {
    if (isConnected && result === "PENDING") {
      sendFrame(base64Frame);
    }
  }, [isConnected, result, sendFrame]);

  // ── Document upload handler ──────────────────────────────────────────────
  const handleDocumentReady = useCallback((base64, docType) => {
    if (!isConnected) return;
    setOcrData(null);
    setIsDocProcessing(true);
    sendDocument(base64, docType);
    setDocumentReady(true);
  }, [isConnected, sendDocument]);

  // ── Trigger final verification ───────────────────────────────────────────
  const handleVerify = useCallback(() => {
    if (!isConnected || result !== "PENDING") return;
    setIsProcessing(true);
    sendVerify();
  }, [isConnected, result, sendVerify]);

  // ── Reset for next voter ─────────────────────────────────────────────────
  const handleReset = useCallback(() => {
    setResult("PENDING");
    setLivenessScore(0);
    setTextureScore(0);
    setDepthScore(0);
    setIsLive(false);
    setFaceMatchScore(null);
    setProcessingMs(null);
    setOcrData(null);
    setReason(null);
    setIsProcessing(false);
    setIsDocProcessing(false);
    setDocumentReady(false);
    setFramesAnalyzed(0);
  }, []);

  const canVerify = isConnected && isLive && documentReady && result === "PENDING" && !isProcessing;
  const isTerminal = ["APPROVED", "REJECTED", "SPOOF_DETECTED", "ALREADY_VOTED"].includes(result);

  return (
    <div className="p-4 lg:p-6 max-w-6xl mx-auto animate-fade-in">
      {/* Header */}
      <div className="flex items-center justify-between mb-6">
        <div>
          <h1 className="text-xl font-bold text-white">Identity Verification</h1>
          <p className="text-xs text-slate-500 mt-0.5">Station: {operator?.station_id || "Unassigned"} · Session: {sessionId.slice(0, 8).toUpperCase()}</p>
        </div>
        {/* Mode selector */}
        <div className="flex gap-1 bg-vv-surface-800 rounded-xl p-1 border border-slate-700">
          {MODES.map(m => (
            <button
              key={m.value}
              onClick={() => { setMode(m.value); handleReset(); }}
              disabled={result !== "PENDING" && !isTerminal}
              className={`flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium transition-colors ${
                mode === m.value ? "bg-vv-blue text-white" : "text-slate-400 hover:text-white"
              }`}
              title={m.label}
            >
              <svg className="w-3 h-3" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d={m.icon} />
              </svg>
              <span className="hidden lg:inline">{m.label}</span>
            </button>
          ))}
        </div>
      </div>

      {/* WS status bar */}
      <WsStatusBar wsState={wsState} reconnectAttempts={reconnectAttempts} />

      {/* Main grid */}
      <div className="grid lg:grid-cols-3 gap-6 mt-4">
        {/* Left: Camera */}
        <div className="lg:col-span-2 space-y-4">
          <div className="bg-vv-surface-800 rounded-xl border border-slate-700 p-4">
            <div className="flex items-center justify-between mb-3">
              <h2 className="text-sm font-semibold text-white flex items-center gap-2">
                <span className="led led-green" />
                Live Camera Feed
              </h2>
              <div className="flex items-center gap-3 text-xs text-slate-500 font-mono">
                <span>Frames: {framesAnalyzed}</span>
                <span>Texture: {Math.round(textureScore)}</span>
                <span>Depth: {Math.round(depthScore)}</span>
              </div>
            </div>
            <LiveCamera
              ref={cameraRef}
              onFrame={handleFrame}
              livenessScore={livenessScore}
              isLive={isLive}
              isProcessing={isProcessing}
              frameRate={isTerminal ? 0 : 5}
              isStreaming={isConnected && result === "PENDING"}
            />
          </div>

          {/* Document upload */}
          {!isTerminal && (
            <div className="bg-vv-surface-800 rounded-xl border border-slate-700 p-4">
              <h2 className="text-sm font-semibold text-white mb-3 flex items-center gap-2">
                <svg className="w-4 h-4 text-slate-400" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M10 6H5a2 2 0 00-2 2v9a2 2 0 002 2h14a2 2 0 002-2V8a2 2 0 00-2-2h-5m-4 0V5a2 2 0 114 0v1m-4 0a2 2 0 104 0m-5 8a2 2 0 100-4 2 2 0 000 4zm0 0c1.306 0 2.417.835 2.83 2M9 14a3.001 3.001 0 00-2.83 2" />
                </svg>
                ID Document
                {documentReady && <span className="ml-auto text-xs text-vv-green-light flex items-center gap-1"><span className="led led-green" />Ready</span>}
              </h2>
              <IdUpload
                onDocumentReady={handleDocumentReady}
                isProcessing={isDocProcessing}
              />
            </div>
          )}
        </div>

        {/* Right: Status + Verify */}
        <div className="space-y-4">
          {/* Verification status */}
          <StatusDisplay
            result={isProcessing ? "PROCESSING" : result}
            livenessScore={livenessScore}
            faceMatchScore={faceMatchScore}
            processingMs={processingMs}
            ocrFields={ocrData}
            reason={reason}
            onReset={handleReset}
          />

          {/* Verify button */}
          {!isTerminal && !isProcessing && (
            <button
              onClick={handleVerify}
              disabled={!canVerify}
              className={`w-full py-4 rounded-xl font-bold text-base tracking-wider transition-all duration-200 ${
                canVerify
                  ? "bg-vv-green hover:bg-vv-green-light text-white shadow-lg"
                  : "bg-slate-700 text-slate-500 cursor-not-allowed"
              }`}
            >
              {!isConnected ? "Connecting…"
                : !isLive ? "Liveness Required"
                : !documentReady ? "Upload Document"
                : "VERIFY IDENTITY"}
            </button>
          )}

          {/* Checklist */}
          {!isTerminal && (
            <div className="bg-vv-surface-800 rounded-xl border border-slate-700 p-4 space-y-2">
              <p className="text-xs font-medium text-slate-400 mb-3">Pipeline Status</p>
              {[
                { label: "WebSocket Connected", done: isConnected },
                { label: "Camera Active", done: true },
                { label: "Liveness Confirmed", done: isLive },
                { label: "Document Uploaded", done: documentReady },
              ].map(item => (
                <div key={item.label} className="flex items-center gap-2 text-xs">
                  <div className={`led ${item.done ? "led-green" : "led-gray"}`} />
                  <span className={item.done ? "text-slate-300" : "text-slate-500"}>{item.label}</span>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

function WsStatusBar({ wsState, reconnectAttempts }) {
  if (wsState === WS_STATE.CONNECTED) return null;

  const configs = {
    [WS_STATE.CONNECTING]: { text: "Connecting to verification server…", color: "text-vv-amber-light", bg: "bg-vv-amber/10 border-vv-amber/30" },
    [WS_STATE.DISCONNECTED]: { text: `Disconnected from server${reconnectAttempts > 0 ? ` (retry ${reconnectAttempts}/5)` : ""}`, color: "text-vv-red-light", bg: "bg-vv-red/10 border-vv-red/30" },
    [WS_STATE.ERROR]: { text: "Connection error — check backend server", color: "text-vv-red-light", bg: "bg-vv-red/10 border-vv-red/30" },
  };

  const cfg = configs[wsState];
  if (!cfg) return null;

  return (
    <div className={`px-3 py-2 rounded-lg border text-xs flex items-center gap-2 ${cfg.bg}`}>
      <div className="w-4 h-4 border border-current border-t-transparent rounded-full animate-spin flex-shrink-0" />
      <span className={cfg.color}>{cfg.text}</span>
    </div>
  );
}
