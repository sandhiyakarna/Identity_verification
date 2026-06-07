"""
PII scrubbing engine (Zero-Disclosure layer) for VeriVote-AI
Ensures no personally identifiable information leaks in logs or API responses.
"""
import re
import structlog
from typing import Any

logger = structlog.get_logger()

# Regex patterns for PII detection
_AADHAAR_RE = re.compile(r"\b\d{4}\s?\d{4}\s?\d{4}\b")
_PAN_RE = re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b")
_PHONE_RE = re.compile(r"\b(?:\+91|0)?[6-9]\d{9}\b")
_EMAIL_RE = re.compile(r"\b[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+\b")
_DOB_RE = re.compile(r"\b\d{2}[/-]\d{2}[/-]\d{4}\b")
_NAME_FIELDS = {"name", "full_name", "first_name", "last_name", "voter_name"}
_SENSITIVE_FIELDS = {"password", "hashed_password", "secret", "token", "embedding"}


class PIIScrubber:
    """
    Scrubs PII from dictionaries, strings, and log records
    before they reach storage or external output.
    """

    @staticmethod
    def scrub_string(text: str) -> str:
        """Replace PII patterns in raw strings."""
        text = _AADHAAR_RE.sub("****-****-XXXX", text)
        text = _PAN_RE.sub("XXXXX****X", text)
        text = _PHONE_RE.sub("+91-XXXXXXXXXX", text)
        text = _EMAIL_RE.sub("***@***.***", text)
        text = _DOB_RE.sub("DD/MM/YYYY", text)
        return text

    @staticmethod
    def scrub_dict(data: dict, depth: int = 0) -> dict:
        """Recursively scrub PII from a dictionary."""
        if depth > 10:
            return data

        scrubbed = {}
        for key, value in data.items():
            key_lower = key.lower()

            if key_lower in _SENSITIVE_FIELDS:
                scrubbed[key] = "***REDACTED***"
            elif key_lower in _NAME_FIELDS and isinstance(value, str):
                val_strip = value.strip()
                if not val_strip:
                    scrubbed[key] = ""
                else:
                    parts = val_strip.split()
                    scrubbed[key] = f"{parts[0][0]}*** {parts[-1][0]}***" if len(parts) > 1 else f"{val_strip[0]}***"
            elif key_lower in {"dob", "date_of_birth", "birth_date"} and isinstance(value, str):
                scrubbed[key] = "DD/MM/YYYY"
            elif key_lower in {"id_number", "aadhaar", "voter_id", "pan"} and isinstance(value, str):
                scrubbed[key] = value[:4] + "XXXX" + value[-2:] if len(value) > 6 else "XXXXXX"
            elif isinstance(value, str):
                scrubbed[key] = PIIScrubber.scrub_string(value)
            elif isinstance(value, dict):
                scrubbed[key] = PIIScrubber.scrub_dict(value, depth + 1)
            elif isinstance(value, list):
                scrubbed[key] = [
                    PIIScrubber.scrub_dict(v, depth + 1) if isinstance(v, dict)
                    else PIIScrubber.scrub_string(v) if isinstance(v, str)
                    else v
                    for v in value
                ]
            else:
                scrubbed[key] = value

        return scrubbed

    @staticmethod
    def safe_log(event: str, **kwargs) -> None:
        """Log an event with PII scrubbed from all keyword arguments."""
        safe_kwargs = PIIScrubber.scrub_dict(kwargs)
        logger.info(event, **safe_kwargs)

    @staticmethod
    def scrub_ocr_result(ocr_data: dict) -> dict:
        """
        Prepare OCR data for external API responses — only expose
        non-sensitive verification status, not raw extracted text.
        """
        return {
            "document_type": ocr_data.get("document_type"),
            "confidence": ocr_data.get("confidence"),
            "fields_detected": list(ocr_data.get("fields", {}).keys()),
            "face_photo_extracted": ocr_data.get("face_photo_extracted", False),
        }

    @staticmethod
    def anonymize_verification_log(log: dict) -> dict:
        """Return a verification log safe for audit exports."""
        return {
            "id": log.get("id"),
            "station_id": log.get("station_id"),
            "session_id": log.get("session_id"),
            "result": log.get("result"),
            "liveness_passed": log.get("liveness_passed"),
            "face_match_passed": log.get("face_match_passed"),
            "processing_ms": log.get("processing_ms"),
            "created_at": log.get("created_at"),
            "mode": log.get("mode"),
        }


pii_scrubber = PIIScrubber()
