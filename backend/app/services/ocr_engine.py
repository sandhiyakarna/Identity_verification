"""
EasyOCR boundary segmentation processing for VeriVote-AI
Parses Name, DOB, Gender, ID Number from Aadhaar, Voter ID, PAN, Employee IDs, Bank IDs
"""
import re
import numpy as np
import structlog
from typing import Optional

logger = structlog.get_logger()

# Lazy-import EasyOCR to avoid slow startup
_reader = None


def _get_reader():
    global _reader
    if _reader is None:
        import easyocr
        _reader = easyocr.Reader(["en", "hi"], gpu=False, verbose=False)
        logger.info("EasyOCR reader initialized")
    return _reader


# ─── Document Type Detection Patterns ────────────────────────────────────────

DOC_PATTERNS = {
    "AADHAAR": re.compile(r"\b\d{4}\s\d{4}\s\d{4}\b"),
    "VOTER_ID": re.compile(r"\b[A-Z]{2,3}\d{7}\b|\bEPIC\b", re.IGNORECASE),
    "PAN": re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b"),
    "DRIVING_LICENSE": re.compile(r"\bDL[-\s]?\d{2}[-\s]?\d{4}[-\s]?\d{7}\b", re.IGNORECASE),
    "PASSPORT": re.compile(r"\b[A-PR-WYa-pr-wy]\d{7}\b"),
}

FIELD_PATTERNS = {
    "id_number": [
        re.compile(r"\b\d{4}\s\d{4}\s\d{4}\b"),          # Aadhaar
        re.compile(r"\b[A-Z]{2,3}\d{7}\b"),               # Voter ID
        re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b"),            # PAN
    ],
    "dob": [
        re.compile(r"\b(\d{2})[/\-.](\d{2})[/\-.](\d{4})\b"),
        re.compile(r"\b(DOB|Date of Birth|D\.O\.B)[\s:]+(\d{2}[/\-.]\d{2}[/\-.]\d{4})\b", re.IGNORECASE),
    ],
    "gender": [
        re.compile(r"\b(MALE|FEMALE|TRANSGENDER|M|F)\b", re.IGNORECASE),
    ],
    "name": [
        re.compile(r"(?:Name|नाम)[\s:]+([A-Z][A-Za-z\s]{2,50})", re.IGNORECASE),
    ],
}


class OCREngine:
    """
    Performs structured text extraction from ID documents using EasyOCR.
    Applies boundary segmentation and confidence scoring.
    """

    def __init__(self):
        self.min_confidence = 0.45
        self._vision_prep = None

    def extract_fields(self, image: np.ndarray, doc_type: str = "auto") -> dict:
        """
        Full OCR pipeline: run EasyOCR, parse fields, detect document type.

        Returns:
            dict with keys: document_type, fields, confidence, face_photo, face_photo_extracted
        """
        reader = _get_reader()
        results = reader.readtext(image, detail=1, paragraph=False)

        # Filter by confidence threshold
        high_conf = [(bbox, text, conf) for bbox, text, conf in results if conf >= self.min_confidence]
        all_text = " ".join(text for _, text, _ in high_conf)
        avg_confidence = sum(conf for _, _, conf in high_conf) / len(high_conf) if high_conf else 0.0

        # Detect document type
        detected_type = doc_type if doc_type != "auto" else self._detect_doc_type(all_text)

        # Extract structured fields
        fields = self._extract_structured_fields(all_text, high_conf, detected_type)

        # Extract face photo from document image
        face_photo = self._extract_face_region(image)

        logger.info(
            "OCR extraction complete",
            doc_type=detected_type,
            fields_found=list(fields.keys()),
            avg_confidence=round(avg_confidence, 3),
        )

        return {
            "document_type": detected_type,
            "fields": fields,
            "confidence": avg_confidence,
            "raw_text": all_text,
            "face_photo": face_photo,
            "face_photo_extracted": face_photo is not None,
            "ocr_results": len(results),
            "filtered_results": len(high_conf),
        }

    def _detect_doc_type(self, text: str) -> str:
        for doc_type, pattern in DOC_PATTERNS.items():
            if pattern.search(text):
                return doc_type
        # Keyword fallback
        text_upper = text.upper()
        if "AADHAAR" in text_upper or "UNIQUE IDENTIFICATION" in text_upper:
            return "AADHAAR"
        if "VOTER" in text_upper or "ELECTION COMMISSION" in text_upper:
            return "VOTER_ID"
        if "PERMANENT ACCOUNT" in text_upper or "INCOME TAX" in text_upper:
            return "PAN"
        if "DRIVING" in text_upper or "LICENCE" in text_upper:
            return "DRIVING_LICENSE"
        return "UNKNOWN"

    def _extract_structured_fields(
        self,
        all_text: str,
        results: list,
        doc_type: str,
    ) -> dict:
        fields = {}

        # ID number
        for pattern in FIELD_PATTERNS["id_number"]:
            match = pattern.search(all_text)
            if match:
                fields["id_number"] = match.group(0).replace(" ", "")
                break

        # Date of birth
        for pattern in FIELD_PATTERNS["dob"]:
            match = pattern.search(all_text)
            if match:
                raw_dob = match.group(0)
                # Normalize to DD/MM/YYYY
                raw_dob = re.sub(r"(?:DOB|Date of Birth|D\.O\.B)[\s:]+", "", raw_dob, flags=re.IGNORECASE)
                fields["dob"] = raw_dob.strip()
                break

        # Gender
        for pattern in FIELD_PATTERNS["gender"]:
            match = pattern.search(all_text)
            if match:
                raw_gender = match.group(1).upper()
                fields["gender"] = "MALE" if raw_gender in ("M", "MALE") else "FEMALE" if raw_gender in ("F", "FEMALE") else raw_gender
                break

        # Name — try pattern first, then positional heuristic
        for pattern in FIELD_PATTERNS["name"]:
            match = pattern.search(all_text)
            if match:
                fields["name"] = match.group(1).strip().title()
                break

        # Aadhaar-specific: VID
        if doc_type == "AADHAAR":
            vid_match = re.search(r"\b\d{16}\b", all_text)
            if vid_match:
                fields["vid"] = vid_match.group(0)

        return fields

    def _extract_face_region(self, image: np.ndarray) -> Optional[np.ndarray]:
        """
        Attempt to locate the face photograph embedded in the document.
        Uses VisionPreprocessor's face detector.
        """
        try:
            if self._vision_prep is None:
                from app.services.vision_prep import VisionPreprocessor
                self._vision_prep = VisionPreprocessor()
            return self._vision_prep.extract_face_from_document(image)
        except Exception as e:
            logger.warning("Face extraction from document failed", error=str(e))
            return None
