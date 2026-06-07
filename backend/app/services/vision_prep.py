"""
OpenCV frame alignments & CLAHE filters for VeriVote-AI
"""
import io
import cv2
import numpy as np
from PIL import Image
import structlog

logger = structlog.get_logger()


class VisionPreprocessor:
    """
    Handles all OpenCV-based image preprocessing for the VeriVote-AI pipeline.
    Responsible for frame decoding, face region alignment, document enhancement,
    and adaptive contrast normalization.
    """

    def __init__(self):
        # Haar cascade for face detection fallback
        self.face_cascade = cv2.CascadeClassifier(
            cv2.data.haarcascades + "haarcascade_frontalface_default.xml"
        )
        # CLAHE for contrast enhancement
        self.clahe = cv2.createCLAHE(clipLimit=3.0, tileGridSize=(8, 8))

    # ─── Frame Decoding ───────────────────────────────────────────────────────

    def decode_frame(self, frame_bytes: bytes) -> np.ndarray | None:
        """Decode raw image bytes (JPEG/PNG/WebP) to a BGR NumPy array."""
        try:
            buf = np.frombuffer(frame_bytes, dtype=np.uint8)
            frame = cv2.imdecode(buf, cv2.IMREAD_COLOR)
            if frame is None or frame.size == 0:
                return None
            return frame
        except Exception as e:
            logger.warning("Frame decode failed", error=str(e))
            return None

    def encode_frame_jpeg(self, frame: np.ndarray, quality: int = 85) -> bytes:
        """Encode a BGR NumPy array to JPEG bytes."""
        _, buf = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, quality])
        return buf.tobytes()

    # ─── Face Frame Preprocessing ────────────────────────────────────────────

    def preprocess_face_frame(self, frame: np.ndarray) -> np.ndarray:
        """
        Apply noise reduction and color normalization to a live camera frame.
        Returns the preprocessed BGR frame.
        """
        # Resize to max 720p for consistent processing speed
        h, w = frame.shape[:2]
        if max(h, w) > 1280:
            scale = 1280 / max(h, w)
            frame = cv2.resize(frame, (int(w * scale), int(h * scale)), interpolation=cv2.INTER_AREA)

        # Gaussian blur for noise reduction
        denoised = cv2.GaussianBlur(frame, (3, 3), 0)

        # Convert to LAB for CLAHE on luminance only
        lab = cv2.cvtColor(denoised, cv2.COLOR_BGR2LAB)
        l, a, b = cv2.split(lab)
        l_enhanced = self.clahe.apply(l)
        lab_enhanced = cv2.merge([l_enhanced, a, b])
        enhanced = cv2.cvtColor(lab_enhanced, cv2.COLOR_LAB2BGR)

        return enhanced

    def detect_and_crop_face(
        self,
        frame: np.ndarray,
        target_size: tuple[int, int] = (112, 112),
        margin: float = 0.25,
    ) -> np.ndarray | None:
        """
        Detect the largest face in the frame, crop it with margin, resize.
        Returns None if no face is detected.
        """
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        faces = self.face_cascade.detectMultiScale(
            gray, scaleFactor=1.1, minNeighbors=5, minSize=(60, 60)
        )

        if len(faces) == 0:
            return None

        # Take the largest face
        x, y, w, h = max(faces, key=lambda f: f[2] * f[3])

        # Add margin
        margin_px_w = int(w * margin)
        margin_px_h = int(h * margin)
        x1 = max(0, x - margin_px_w)
        y1 = max(0, y - margin_px_h)
        x2 = min(frame.shape[1], x + w + margin_px_w)
        y2 = min(frame.shape[0], y + h + margin_px_h)

        face_crop = frame[y1:y2, x1:x2]
        face_resized = cv2.resize(face_crop, target_size, interpolation=cv2.INTER_LANCZOS4)
        return face_resized

    def align_face(self, face_image: np.ndarray) -> np.ndarray:
        """
        Align face to canonical orientation using eye landmarks.
        Fallback: return the image unchanged if landmarks not found.
        """
        # Simplified alignment using Haar eye cascade
        eye_cascade = cv2.CascadeClassifier(
            cv2.data.haarcascades + "haarcascade_eye.xml"
        )
        gray = cv2.cvtColor(face_image, cv2.COLOR_BGR2GRAY)
        eyes = eye_cascade.detectMultiScale(gray, scaleFactor=1.1, minNeighbors=4)

        if len(eyes) < 2:
            return face_image

        # Sort eyes by x-coordinate (left, right)
        eyes = sorted(eyes, key=lambda e: e[0])
        left_eye = eyes[0]
        right_eye = eyes[1]

        lx = left_eye[0] + left_eye[2] // 2
        ly = left_eye[1] + left_eye[3] // 2
        rx = right_eye[0] + right_eye[2] // 2
        ry = right_eye[1] + right_eye[3] // 2

        # Calculate rotation angle
        dy = ry - ly
        dx = rx - lx
        angle = np.degrees(np.arctan2(dy, dx))

        # Rotate image
        center = (face_image.shape[1] // 2, face_image.shape[0] // 2)
        M = cv2.getRotationMatrix2D(center, angle, 1.0)
        aligned = cv2.warpAffine(face_image, M, (face_image.shape[1], face_image.shape[0]))
        return aligned

    # ─── Document Enhancement ─────────────────────────────────────────────────

    def enhance_document(self, image: np.ndarray) -> np.ndarray:
        """
        Enhance an ID document image for optimal OCR accuracy.
        Applies adaptive thresholding, perspective correction, and contrast normalization.
        """
        # Step 1: Deskew
        deskewed = self._deskew(image)

        # Step 2: Adaptive thresholding on grayscale (removes background reflections)
        gray = cv2.cvtColor(deskewed, cv2.COLOR_BGR2GRAY)
        adaptive_thresh = cv2.adaptiveThreshold(
            gray, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, 11, 2
        )

        # Step 3: Morphological denoising
        kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (2, 2))
        morphed = cv2.morphologyEx(adaptive_thresh, cv2.MORPH_CLOSE, kernel)

        # Convert back to BGR (EasyOCR accepts both gray and BGR)
        result = cv2.cvtColor(morphed, cv2.COLOR_GRAY2BGR)
        return result

    def _deskew(self, image: np.ndarray) -> np.ndarray:
        """Correct slight rotation in scanned/photographed documents."""
        gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        edges = cv2.Canny(gray, 50, 150, apertureSize=3)
        lines = cv2.HoughLines(edges, 1, np.pi / 180, threshold=100)

        if lines is None:
            return image

        angles = []
        for line in lines[:20]:
            rho, theta = line[0]
            angle = np.degrees(theta) - 90
            if -45 < angle < 45:
                angles.append(angle)

        if not angles:
            return image

        median_angle = np.median(angles)
        if abs(median_angle) < 0.5:
            return image

        h, w = image.shape[:2]
        center = (w // 2, h // 2)
        M = cv2.getRotationMatrix2D(center, median_angle, 1.0)
        deskewed = cv2.warpAffine(
            image, M, (w, h), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE
        )
        return deskewed

    def detect_document_boundary(self, image: np.ndarray) -> np.ndarray | None:
        """
        Detect and return a perspective-corrected crop of the ID document.
        Returns None if document boundary not found.
        """
        gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        blurred = cv2.GaussianBlur(gray, (5, 5), 0)
        edged = cv2.Canny(blurred, 75, 200)

        contours, _ = cv2.findContours(edged, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
        contours = sorted(contours, key=cv2.contourArea, reverse=True)[:5]

        doc_contour = None
        for contour in contours:
            peri = cv2.arcLength(contour, True)
            approx = cv2.approxPolyDP(contour, 0.02 * peri, True)
            if len(approx) == 4:
                doc_contour = approx
                break

        if doc_contour is None:
            return None

        return self._four_point_transform(image, doc_contour.reshape(4, 2))

    def _four_point_transform(self, image: np.ndarray, pts: np.ndarray) -> np.ndarray:
        """Perspective transform to get a top-down view of a document."""
        rect = self._order_points(pts)
        (tl, tr, br, bl) = rect

        widthA = np.linalg.norm(br - bl)
        widthB = np.linalg.norm(tr - tl)
        maxWidth = max(int(widthA), int(widthB))

        heightA = np.linalg.norm(tr - br)
        heightB = np.linalg.norm(tl - bl)
        maxHeight = max(int(heightA), int(heightB))

        dst = np.array([
            [0, 0], [maxWidth - 1, 0],
            [maxWidth - 1, maxHeight - 1], [0, maxHeight - 1],
        ], dtype="float32")

        M = cv2.getPerspectiveTransform(rect, dst)
        warped = cv2.warpPerspective(image, M, (maxWidth, maxHeight))
        return warped

    def _order_points(self, pts: np.ndarray) -> np.ndarray:
        rect = np.zeros((4, 2), dtype="float32")
        s = pts.sum(axis=1)
        rect[0] = pts[np.argmin(s)]  # top-left
        rect[2] = pts[np.argmax(s)]  # bottom-right
        diff = np.diff(pts, axis=1)
        rect[1] = pts[np.argmin(diff)]  # top-right
        rect[3] = pts[np.argmax(diff)]  # bottom-left
        return rect

    # ─── Face Photo Extraction from Document ─────────────────────────────────

    def extract_face_from_document(self, doc_image: np.ndarray) -> np.ndarray | None:
        """
        Locate and crop the printed face photograph from an ID document.
        Returns the face image or None if not found.
        """
        # Face photos are typically in the left 40% of the document
        h, w = doc_image.shape[:2]
        left_region = doc_image[:, :int(w * 0.45)]
        face = self.detect_and_crop_face(left_region, target_size=(112, 112), margin=0.1)
        if face is not None:
            return face

        # Fallback: search entire document
        return self.detect_and_crop_face(doc_image, target_size=(112, 112), margin=0.1)
