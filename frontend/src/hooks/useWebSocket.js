/**
 * useWebSocket — Live loop frame-buffer pipeline manager
 * Manages WebSocket connection for VeriVote-AI real-time verification stream.
 */
import { useEffect, useRef, useCallback, useState } from "react";

const WS_BASE = process.env.REACT_APP_WS_URL || "ws://localhost:8000/ws";

export const WS_STATE = {
  CONNECTING: "CONNECTING",
  CONNECTED: "CONNECTED",
  DISCONNECTED: "DISCONNECTED",
  ERROR: "ERROR",
};

/**
 * @param {Object} opts
 * @param {string} opts.stationId
 * @param {string} opts.mode  — "ELECTION" | "KYC" | "ACCESS"
 * @param {string} opts.sessionId
 * @param {function} opts.onMessage — callback(parsedMessage)
 * @param {boolean} opts.autoConnect
 */
export function useWebSocket({
  stationId = "STATION_001",
  mode = "ELECTION",
  sessionId,
  onMessage,
  autoConnect = true,
}) {
  const wsRef = useRef(null);
  const reconnectTimer = useRef(null);
  const frameInterval = useRef(null);
  const reconnectAttemptsRef = useRef(0);
  const [wsState, setWsState] = useState(WS_STATE.DISCONNECTED);
  const [reconnectAttempts, setReconnectAttempts] = useState(0);
  const MAX_RECONNECTS = 5;
  const RECONNECT_DELAY_MS = 2000;

  const connect = useCallback(() => {
    if (wsRef.current?.readyState === WebSocket.OPEN) return;

    const sid = sessionId || crypto.randomUUID();
    const url = `${WS_BASE}/verify?station_id=${stationId}&mode=${mode}&session_id=${sid}`;

    setWsState(WS_STATE.CONNECTING);
    const ws = new WebSocket(url);
    wsRef.current = ws;

    ws.onopen = () => {
      setWsState(WS_STATE.CONNECTED);
      reconnectAttemptsRef.current = 0;
      setReconnectAttempts(0);
    };

    ws.onmessage = (event) => {
      try {
        const msg = JSON.parse(event.data);
        onMessage?.(msg);
      } catch (e) {
        console.warn("[WS] Failed to parse message:", e);
      }
    };

    ws.onclose = (event) => {
      setWsState(WS_STATE.DISCONNECTED);
      wsRef.current = null;
      const currentAttempts = reconnectAttemptsRef.current;
      if (!event.wasClean && currentAttempts < MAX_RECONNECTS) {
        reconnectTimer.current = setTimeout(() => {
          reconnectAttemptsRef.current = currentAttempts + 1;
          setReconnectAttempts(currentAttempts + 1);
          connect();
        }, RECONNECT_DELAY_MS * Math.pow(1.5, currentAttempts));
      }
    };

    ws.onerror = () => {
      setWsState(WS_STATE.ERROR);
    };
  }, [stationId, mode, sessionId, onMessage]);

  const disconnect = useCallback(() => {
    clearInterval(frameInterval.current);
    clearTimeout(reconnectTimer.current);
    wsRef.current?.close(1000, "User disconnected");
    wsRef.current = null;
    setWsState(WS_STATE.DISCONNECTED);
  }, []);

  const sendFrame = useCallback((base64Frame) => {
    if (wsRef.current?.readyState !== WebSocket.OPEN) return;
    wsRef.current.send(JSON.stringify({ type: "FRAME", data: base64Frame }));
  }, []);

  const sendDocument = useCallback((base64Doc, docType = "auto") => {
    if (wsRef.current?.readyState !== WebSocket.OPEN) return;
    wsRef.current.send(JSON.stringify({ type: "DOCUMENT", data: base64Doc, doc_type: docType }));
  }, []);

  const sendVerify = useCallback(() => {
    if (wsRef.current?.readyState !== WebSocket.OPEN) return;
    wsRef.current.send(JSON.stringify({ type: "VERIFY" }));
  }, []);

  // Start streaming frames from a video element
  const startFrameStream = useCallback((videoEl, canvasEl, fps = 5) => {
    clearInterval(frameInterval.current);
    if (!videoEl || !canvasEl) return;

    const ctx = canvasEl.getContext("2d");
    const interval = Math.floor(1000 / fps);

    frameInterval.current = setInterval(() => {
      if (wsRef.current?.readyState !== WebSocket.OPEN) return;
      if (videoEl.readyState < 2) return;

      canvasEl.width = videoEl.videoWidth || 640;
      canvasEl.height = videoEl.videoHeight || 480;
      ctx.drawImage(videoEl, 0, 0, canvasEl.width, canvasEl.height);

      canvasEl.toBlob(
        (blob) => {
          if (!blob) return;
          const reader = new FileReader();
          reader.onloadend = () => {
            const base64 = reader.result.split(",")[1];
            sendFrame(base64);
          };
          reader.readAsDataURL(blob);
        },
        "image/jpeg",
        0.7
      );
    }, interval);
  }, [sendFrame]);

  const stopFrameStream = useCallback(() => {
    clearInterval(frameInterval.current);
  }, []);

  useEffect(() => {
    if (autoConnect) connect();
    return () => disconnect();
  }, []); // eslint-disable-line

  return {
    wsState,
    reconnectAttempts,
    connect,
    disconnect,
    sendFrame,
    sendDocument,
    sendVerify,
    startFrameStream,
    stopFrameStream,
    isConnected: wsState === WS_STATE.CONNECTED,
  };
}
