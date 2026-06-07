"""
Live analysis canvas stream channel — WebSocket handler for VeriVote-AI
"""
import asyncio
import base64
import json
import time
import uuid
import structlog
from fastapi import APIRouter, WebSocket, WebSocketDisconnect, Query
from fastapi.websockets import WebSocketState

from config import settings
from app.services.vision_prep import VisionPreprocessor
from app.services.liveness_pad import LivenessPadDetector
from app.services.ocr_engine import OCREngine
from app.services.recognition import FaceRecognitionEngine
from app.services.election_mgr import ElectionManager
from app.database.connection import AsyncPGSession

logger = structlog.get_logger()
router = APIRouter()

# Global model instances (loaded once at startup)
_vision_prep: VisionPreprocessor | None = None
_liveness_pad: LivenessPadDetector | None = None
_ocr_engine: OCREngine | None = None
_recognition: FaceRecognitionEngine | None = None


def _get_models():
    global _vision_prep, _liveness_pad, _ocr_engine, _recognition
    if _vision_prep is None:
        _vision_prep = VisionPreprocessor()
        _liveness_pad = LivenessPadDetector(
            mobilenet_path=settings.mobilenet_model_path,
            midas_path=settings.midas_model_path,
        )
        _ocr_engine = OCREngine()
        _recognition = FaceRecognitionEngine(model_path=settings.arcface_model_path)
    return _vision_prep, _liveness_pad, _ocr_engine, _recognition


class ConnectionManager:
    def __init__(self):
        self.active_connections: dict[str, WebSocket] = {}

    async def connect(self, websocket: WebSocket, session_id: str):
        await websocket.accept()
        self.active_connections[session_id] = websocket
        logger.info("WebSocket connected", session_id=session_id, total=len(self.active_connections))

    def disconnect(self, session_id: str):
        self.active_connections.pop(session_id, None)
        logger.info("WebSocket disconnected", session_id=session_id)

    async def send_json(self, session_id: str, data: dict):
        ws = self.active_connections.get(session_id)
        if ws and ws.client_state == WebSocketState.CONNECTED:
            await ws.send_json(data)


manager = ConnectionManager()


@router.websocket("/ws/verify")
async def verification_websocket(
    websocket: WebSocket,
    station_id: str = Query(default="STATION_001"),
    mode: str = Query(default="ELECTION"),
    session_id: str = Query(default_factory=lambda: str(uuid.uuid4())),
):
    """
    WebSocket endpoint for real-time verification pipeline.

    Message types from client:
    - FRAME: Base64-encoded camera frame for liveness checking
    - DOCUMENT: Base64-encoded document image for OCR
    - VERIFY: Trigger full verification pipeline

    Message types to client:
    - LIVENESS_UPDATE: Rolling liveness score update
    - OCR_RESULT: Extracted document fields
    - VERIFICATION_RESULT: Final pass/fail decision
    - ERROR: Pipeline error notification
    """
    await manager.connect(websocket, session_id)
    vision_prep, liveness_pad, ocr_engine, recognition = _get_models()

    liveness_scores: list[float] = []
    current_face_embedding: list[float] | None = None
    document_data: dict | None = None

    try:
        while True:
            raw = await websocket.receive_text()
            message = json.loads(raw)
            msg_type = message.get("type")
            t_start = time.perf_counter()
            if msg_type == "FRAME":
                # Process single camera frame for liveness
                frame_b64 = message.get("data", "")
                try:
                    frame_bytes = base64.b64decode(frame_b64)
                except Exception:
                    await manager.send_json(session_id, {
                        "type": "ERROR",
                        "message": "Invalid base64 payload for FRAME",
                    })
                    continue
                frame = vision_prep.decode_frame(frame_bytes)

                if frame is None:
                    continue

                # Preprocess frame
                processed = vision_prep.preprocess_face_frame(frame)

                # Liveness check on rolling window
                score, texture_s, depth_s, face_region = await asyncio.to_thread(
                    liveness_pad.analyze_frame, processed
                )
                liveness_scores.append(score)
                if len(liveness_scores) > 30:
                    liveness_scores.pop(0)

                # Extract face embedding if liveness score is acceptable
                if face_region is not None and score > settings.liveness_threshold:
                    embedding = await asyncio.to_thread(
                        recognition.extract_embedding, face_region
                    )
                    if embedding is not None:
                        current_face_embedding = embedding

                rolling_avg = sum(liveness_scores) / len(liveness_scores) if liveness_scores else 0

                await manager.send_json(session_id, {
                    "type": "LIVENESS_UPDATE",
                    "liveness_score": round(rolling_avg, 2),
                    "texture_score": round(texture_s, 2),
                    "depth_score": round(depth_s, 2),
                    "is_live": rolling_avg >= settings.liveness_threshold,
                    "frames_analyzed": len(liveness_scores),
                    "processing_ms": round((time.perf_counter() - t_start) * 1000, 1),
                })

            elif msg_type == "DOCUMENT":
                # Process uploaded ID document
                doc_b64 = message.get("data", "")
                doc_type = message.get("doc_type", "auto")
                try:
                    doc_bytes = base64.b64decode(doc_b64)
                except Exception:
                    await manager.send_json(session_id, {
                        "type": "ERROR",
                        "message": "Invalid base64 payload for DOCUMENT",
                    })
                    continue
                doc_image = vision_prep.decode_frame(doc_bytes)

                if doc_image is None:
                    await manager.send_json(session_id, {
                        "type": "ERROR",
                        "message": "Could not decode document image",
                    })
                    continue

                # OCR pipeline
                enhanced = vision_prep.enhance_document(doc_image)
                ocr_result = await asyncio.to_thread(
                    ocr_engine.extract_fields, enhanced, doc_type
                )
                document_data = ocr_result

                await manager.send_json(session_id, {
                    "type": "OCR_RESULT",
                    "document_type": ocr_result.get("document_type"),
                    "fields_detected": list(ocr_result.get("fields", {}).keys()),
                    "confidence": round(ocr_result.get("confidence", 0), 2),
                    "face_photo_extracted": ocr_result.get("face_photo_extracted", False),
                    "processing_ms": round((time.perf_counter() - t_start) * 1000, 1),
                })

            elif msg_type == "VERIFY":
                # Full verification pipeline
                if not liveness_scores:
                    await manager.send_json(session_id, {
                        "type": "VERIFICATION_RESULT",
                        "result": "REJECTED",
                        "reason": "No liveness frames captured",
                    })
                    continue

                avg_liveness = sum(liveness_scores) / len(liveness_scores)

                # Step 1: Liveness gate
                if avg_liveness < settings.liveness_threshold:
                    await manager.send_json(session_id, {
                        "type": "VERIFICATION_RESULT",
                        "result": "SPOOF_DETECTED",
                        "liveness_score": round(avg_liveness, 2),
                        "reason": "FAKE DETECTED — Liveness check failed",
                        "processing_ms": round((time.perf_counter() - t_start) * 1000, 1),
                    })
                    continue

                # Step 2: Face matching
                face_match_score = 0.0
                if document_data and document_data.get("face_photo") is not None and current_face_embedding:
                    doc_embedding = await asyncio.to_thread(
                        recognition.extract_embedding, document_data["face_photo"]
                    )
                    if doc_embedding:
                        face_match_score = recognition.cosine_similarity(
                            current_face_embedding, doc_embedding
                        )

                face_match_passed = face_match_score >= settings.face_match_threshold

                if not face_match_passed:
                    await manager.send_json(session_id, {
                        "type": "VERIFICATION_RESULT",
                        "result": "REJECTED",
                        "liveness_score": round(avg_liveness, 2),
                        "face_match_score": round(face_match_score, 4),
                        "reason": "Face does not match ID document",
                        "processing_ms": round((time.perf_counter() - t_start) * 1000, 1),
                    })
                    continue

                # Step 3: Election mode — database eligibility + atomic vote cast
                voter_id = (document_data or {}).get("fields", {}).get("id_number", "")
                election_result = None
                if mode == "ELECTION" and voter_id:
                    async with AsyncPGSession() as db_session:
                        election_mgr = ElectionManager(db_session)
                        success, reason = await election_mgr.process_vote(voter_id)
                    election_result = reason
                    if not success:
                        await manager.send_json(session_id, {
                            "type": "VERIFICATION_RESULT",
                            "result": reason,
                            "liveness_score": round(avg_liveness, 2),
                            "face_match_score": round(face_match_score, 4),
                            "reason": "ALREADY VOTED" if reason == "ALREADY_VOTED" else reason,
                            "processing_ms": round((time.perf_counter() - t_start) * 1000, 1),
                        })
                        continue

                await manager.send_json(session_id, {
                    "type": "VERIFICATION_RESULT",
                    "result": "APPROVED",
                    "liveness_score": round(avg_liveness, 2),
                    "face_match_score": round(face_match_score, 4),
                    "election_status": election_result,
                    "processing_ms": round((time.perf_counter() - t_start) * 1000, 1),
                })

    except WebSocketDisconnect:
        manager.disconnect(session_id)
    except Exception as e:
        logger.exception("WebSocket pipeline error", session_id=session_id, error=str(e))
        if websocket.client_state == WebSocketState.CONNECTED:
            await websocket.send_json({"type": "ERROR", "message": str(e)})
        manager.disconnect(session_id)
