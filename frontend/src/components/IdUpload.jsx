/**
 * IdUpload — Document upload & crop staging workspace
 * Handles file drop, camera capture, and image crop before OCR submission.
 */
import React, { useState, useRef, useCallback } from "react";
import { useDropzone } from "react-dropzone";

const ACCEPTED_TYPES = { "image/*": [".jpg", ".jpeg", ".png", ".webp", ".bmp"] };
const MAX_SIZE = 10 * 1024 * 1024; // 10MB

const DOC_TYPES = [
  { value: "auto", label: "Auto-detect" },
  { value: "AADHAAR", label: "Aadhaar Card" },
  { value: "VOTER_ID", label: "Voter ID (EPIC)" },
  { value: "PAN", label: "PAN Card" },
  { value: "DRIVING_LICENSE", label: "Driving License" },
  { value: "PASSPORT", label: "Passport" },
];

export default function IdUpload({ onDocumentReady, isProcessing = false }) {
  const [preview, setPreview] = useState(null);
  const [docType, setDocType] = useState("auto");
  const [error, setError] = useState(null);

  const processFile = useCallback((file) => {
    if (!file) return;
    if (file.size > MAX_SIZE) {
      setError("File too large (max 10MB)");
      return;
    }
    setError(null);

    const reader = new FileReader();
    reader.onload = (e) => {
      const dataUrl = e.target.result;
      setPreview(dataUrl);
      const base64 = dataUrl.split(",")[1];
      onDocumentReady?.(base64, docType);
    };
    reader.readAsDataURL(file);
  }, [docType, onDocumentReady]);

  const { getRootProps, getInputProps, isDragActive, inputRef } = useDropzone({
    onDrop: (accepted) => { if (accepted[0]) processFile(accepted[0]); },
    onDropRejected: () => setError("Invalid file type or too large"),
    accept: ACCEPTED_TYPES,
    maxSize: MAX_SIZE,
    multiple: false,
    disabled: isProcessing,
  });

  const clearDocument = () => {
    setPreview(null);
    setError(null);
    if (inputRef.current) inputRef.current.value = "";
  };

  return (
    <div className="space-y-3">
      {/* Document type selector */}
      <div className="flex items-center gap-2">
        <label className="text-xs text-slate-400 whitespace-nowrap">Doc Type:</label>
        <select
          value={docType}
          onChange={e => setDocType(e.target.value)}
          disabled={isProcessing}
          className="flex-1 bg-vv-surface-900 border border-slate-600 rounded-lg px-2 py-1.5 text-xs text-white focus:outline-none focus:border-vv-blue-light transition-colors"
        >
          {DOC_TYPES.map(dt => (
            <option key={dt.value} value={dt.value}>{dt.label}</option>
          ))}
        </select>
      </div>

      {/* Drop zone */}
      {!preview ? (
        <div
          {...getRootProps()}
          className={`relative rounded-xl border-2 border-dashed cursor-pointer transition-all duration-200 flex flex-col items-center justify-center p-6 text-center min-h-[160px] ${
            isDragActive
              ? "border-vv-blue-light bg-vv-blue/5"
              : "border-slate-600 hover:border-slate-500 hover:bg-slate-800/50"
          } ${isProcessing ? "opacity-50 pointer-events-none" : ""}`}
        >
          <input {...getInputProps()} />
          <svg className="w-8 h-8 text-slate-500 mb-3" fill="none" viewBox="0 0 24 24" stroke="currentColor">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5} d="M7 16a4 4 0 01-.88-7.903A5 5 0 1115.9 6L16 6a5 5 0 011 9.9M15 13l-3-3m0 0l-3 3m3-3v12" />
          </svg>
          <p className="text-sm text-slate-400 font-medium">
            {isDragActive ? "Drop document here" : "Drop ID document or click to browse"}
          </p>
          <p className="text-xs text-slate-500 mt-1">JPEG, PNG, WebP · max 10MB</p>
        </div>
      ) : (
        /* Preview with overlay controls */
        <div className="relative rounded-xl overflow-hidden bg-vv-surface-900 border border-slate-700">
          <img
            src={preview}
            alt="ID Document preview"
            className="w-full object-contain max-h-48"
          />
          {/* Processing overlay */}
          {isProcessing && (
            <div className="absolute inset-0 bg-black/60 flex items-center justify-center">
              <div className="text-center">
                <div className="w-6 h-6 border-2 border-vv-blue-light border-t-transparent rounded-full animate-spin mx-auto mb-2" />
                <p className="text-xs text-slate-300">Extracting fields…</p>
              </div>
            </div>
          )}
          {/* Controls */}
          {!isProcessing && (
            <div className="absolute top-2 right-2 flex gap-1">
              <button
                onClick={() => {
                  const base64 = preview.split(",")[1];
                  onDocumentReady?.(base64, docType);
                }}
                className="bg-vv-blue/80 hover:bg-vv-blue text-white text-xs px-2 py-1 rounded-lg transition-colors"
              >
                Re-process
              </button>
              <button
                onClick={clearDocument}
                className="bg-slate-700/80 hover:bg-slate-600 text-white text-xs px-2 py-1 rounded-lg transition-colors"
              >
                Clear
              </button>
            </div>
          )}
        </div>
      )}

      {error && (
        <p className="text-xs text-vv-red-light">{error}</p>
      )}
    </div>
  );
}
