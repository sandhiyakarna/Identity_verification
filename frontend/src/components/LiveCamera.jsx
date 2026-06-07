/**
 * LiveCamera — WebRTC camera loop canvas controller
 * Handles camera access, rendering, face overlay, and frame streaming.
 */
import React, { useRef, useEffect, useState, useCallback, forwardRef, useImperativeHandle } from "react";

const CONSTRAINTS = {
  video: {
    width: { ideal: 1280 },
    height: { ideal: 720 },
    facingMode: "user",
    frameRate: { ideal: 30 },
  },
  audio: false,
};

const LiveCamera = forwardRef(function LiveCamera(
  {
    onStream,
    onFrame,
    livenessScore = 0,
    isLive = false,
    isProcessing = false,
    showReticle = true,
    frameRate = 5,
    isStreaming = true,
  },
  ref
) {
  const videoRef = useRef(null);
  const canvasRef = useRef(null);
  const streamRef = useRef(null);
  const intervalRef = useRef(null);
  const [cameraReady, setCameraReady] = useState(false);
  const [cameraError, setCameraError] = useState(null);
  const [mirrored, setMirrored] = useState(true);

  const startCamera = useCallback(async () => {
    try {
      const stream = await navigator.mediaDevices.getUserMedia(CONSTRAINTS);
      streamRef.current = stream;
      if (videoRef.current) {
        videoRef.current.srcObject = stream;
        await videoRef.current.play();
        setCameraReady(true);
        setCameraError(null);
        onStream?.(stream);
      }
    } catch (err) {
      setCameraError(err.name === "NotAllowedError"
        ? "Camera access denied. Please allow camera permissions."
        : `Camera error: ${err.message}`);
    }
  }, [onStream]);

  const stopCamera = useCallback(() => {
    clearInterval(intervalRef.current);
    streamRef.current?.getTracks().forEach(t => t.stop());
    streamRef.current = null;
    setCameraReady(false);
  }, []);

  // Expose controls to parent via ref
  useImperativeHandle(ref, () => ({
    startCamera,
    stopCamera,
    captureFrame: () => {
      if (!videoRef.current || !canvasRef.current) return null;
      const canvas = canvasRef.current;
      const ctx = canvas.getContext("2d");
      canvas.width = videoRef.current.videoWidth;
      canvas.height = videoRef.current.videoHeight;
      if (mirrored) {
        ctx.translate(canvas.width, 0);
        ctx.scale(-1, 1);
      }
      ctx.drawImage(videoRef.current, 0, 0);
      if (mirrored) ctx.setTransform(1, 0, 0, 1, 0, 0);
      return canvas.toDataURL("image/jpeg", 0.85).split(",")[1];
    },
    videoEl: videoRef.current,
    canvasEl: canvasRef.current,
  }));

  // Start frame streaming to parent
  useEffect(() => {
    if (!cameraReady || !onFrame || !isStreaming || frameRate <= 0) return;
    clearInterval(intervalRef.current);
    const ms = Math.floor(1000 / frameRate);

    intervalRef.current = setInterval(() => {
      if (!videoRef.current || !canvasRef.current) return;
      const v = videoRef.current;
      const c = canvasRef.current;
      if (v.readyState < 2) return;

      const ctx = c.getContext("2d");
      c.width = v.videoWidth || 640;
      c.height = v.videoHeight || 480;
      if (mirrored) { ctx.translate(c.width, 0); ctx.scale(-1, 1); }
      ctx.drawImage(v, 0, 0);
      if (mirrored) ctx.setTransform(1, 0, 0, 1, 0, 0);

      c.toBlob(blob => {
        if (!blob) return;
        const reader = new FileReader();
        reader.onloadend = () => onFrame(reader.result.split(",")[1]);
        reader.readAsDataURL(blob);
      }, "image/jpeg", 0.7);
    }, ms);

    return () => clearInterval(intervalRef.current);
  }, [cameraReady, onFrame, frameRate, mirrored, isStreaming]);

  useEffect(() => {
    startCamera();
    return () => stopCamera();
  }, []); // eslint-disable-line

  const livenessColor = isLive ? "#22c55e" : livenessScore > 30 ? "#f59e0b" : "#ef4444";
  const livenessLabel = isLive ? "LIVE" : livenessScore > 30 ? "CHECKING" : "NOT LIVE";

  return (
    <div className="relative bg-black rounded-xl overflow-hidden select-none" style={{ aspectRatio: "16/9" }}>
      {/* Video element */}
      <video
        ref={videoRef}
        className="absolute inset-0 w-full h-full object-cover"
        style={{ transform: mirrored ? "scaleX(-1)" : "none" }}
        playsInline
        muted
      />

      {/* Hidden canvas for frame capture */}
      <canvas ref={canvasRef} className="hidden" />

      {/* Camera not ready overlay */}
      {!cameraReady && !cameraError && (
        <div className="absolute inset-0 flex items-center justify-center bg-vv-surface-950">
          <div className="text-center">
            <div className="w-8 h-8 border-2 border-vv-blue-light border-t-transparent rounded-full animate-spin mx-auto mb-3" />
            <p className="text-slate-400 text-sm">Initializing camera…</p>
          </div>
        </div>
      )}

      {/* Camera error overlay */}
      {cameraError && (
        <div className="absolute inset-0 flex items-center justify-center bg-vv-surface-950 p-6">
          <div className="text-center">
            <svg className="w-12 h-12 text-vv-red mx-auto mb-3" fill="none" viewBox="0 0 24 24" stroke="currentColor">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5} d="M15 10l4.553-2.069A1 1 0 0121 8.87v6.26a1 1 0 01-1.447.894L15 14M3 8a2 2 0 012-2h8a2 2 0 012 2v8a2 2 0 01-2 2H5a2 2 0 01-2-2V8z" />
            </svg>
            <p className="text-vv-red-light text-sm font-medium mb-1">Camera Unavailable</p>
            <p className="text-slate-400 text-xs">{cameraError}</p>
            <button
              onClick={startCamera}
              className="mt-3 text-xs text-vv-blue-light hover:underline"
            >
              Retry
            </button>
          </div>
        </div>
      )}

      {cameraReady && (
        <>
          {/* Scan line effect when processing */}
          {isProcessing && (
            <div className="absolute inset-0 pointer-events-none scan-effect overflow-hidden" />
          )}

          {/* Reticle / face guide */}
          {showReticle && (
            <div className="reticle">
              <div className="reticle-inner w-full h-full" />
            </div>
          )}

          {/* Liveness status bar */}
          <div className="absolute bottom-0 left-0 right-0 bg-gradient-to-t from-black/80 to-transparent p-4">
            <div className="flex items-center justify-between mb-2">
              <div className="flex items-center gap-2">
                <div className="led" style={{ background: livenessColor, boxShadow: `0 0 6px ${livenessColor}` }} />
                <span className="text-xs font-mono font-bold" style={{ color: livenessColor }}>{livenessLabel}</span>
              </div>
              <span className="text-xs font-mono text-slate-400">{Math.round(livenessScore)}/100</span>
            </div>
            {/* Score bar */}
            <div className="h-1 bg-slate-700 rounded-full overflow-hidden">
              <div
                className="h-full rounded-full transition-all duration-300"
                style={{ width: `${livenessScore}%`, background: livenessColor }}
              />
            </div>
          </div>

          {/* Mirror toggle */}
          <button
            onClick={() => setMirrored(m => !m)}
            className="absolute top-2 right-2 bg-black/50 hover:bg-black/70 text-white rounded-lg p-1.5 transition-colors"
            title="Toggle mirror"
          >
            <svg className="w-3.5 h-3.5" fill="none" viewBox="0 0 24 24" stroke="currentColor">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M8 7h12m0 0l-4-4m4 4l-4 4m0 6H4m0 0l4 4m-4-4l4-4" />
            </svg>
          </button>
        </>
      )}
    </div>
  );
});

export default LiveCamera;
