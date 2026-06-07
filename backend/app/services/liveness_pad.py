"""
Fused Texture & MiDaS contour tracking for liveness / anti-spoofing detection
Uses MobileNetV3 (texture) + MiDaS INT8 (depth) for presentation attack detection
"""
import numpy as np
import cv2
import structlog
from pathlib import Path
from typing import Optional

logger = structlog.get_logger()

# ONNX Runtime lazy import
_ort = None


def _get_ort():
    global _ort
    if _ort is None:
        import onnxruntime as ort
        _ort = ort
    return _ort


class LivenessPadDetector:
    """
    Fused liveness detection using:
    - MobileNetV3 texture classifier: detects print/screen texture artifacts
    - MiDaS INT8 depth estimator: validates spatial depth gradient (∇D)

    Spoof decision: score < threshold → FAKE DETECTED
    """

    # MiDaS input dimensions
    MIDAS_INPUT_SIZE = (256, 256)
    # MobileNet input dimensions
    MOBILENET_INPUT_SIZE = (224, 224)
    # Minimum face region size for valid analysis
    MIN_FACE_SIZE = (48, 48)

    def __init__(self, mobilenet_path: str, midas_path: str):
        self.mobilenet_path = mobilenet_path
        self.midas_path = midas_path
        self._mobilenet_session = None
        self._midas_session = None
        self._models_available = False
        self._try_load_models()

    def _try_load_models(self):
        ort = _get_ort()
        opts = ort.SessionOptions()
        opts.intra_op_num_threads = 2
        opts.inter_op_num_threads = 2
        opts.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL

        mobilenet_ok = Path(self.mobilenet_path).exists()
        midas_ok = Path(self.midas_path).exists()

        if mobilenet_ok:
            try:
                self._mobilenet_session = ort.InferenceSession(
                    self.mobilenet_path, sess_options=opts,
                    providers=["CPUExecutionProvider"]
                )
                logger.info("MobileNetV3 texture model loaded", path=self.mobilenet_path)
            except Exception as e:
                logger.warning("MobileNetV3 load failed — using heuristic fallback", error=str(e))

        if midas_ok:
            try:
                self._midas_session = ort.InferenceSession(
                    self.midas_path, sess_options=opts,
                    providers=["CPUExecutionProvider"]
                )
                logger.info("MiDaS INT8 depth model loaded", path=self.midas_path)
            except Exception as e:
                logger.warning("MiDaS load failed — using gradient fallback", error=str(e))

        self._models_available = (
            self._mobilenet_session is not None and self._midas_session is not None
        )
        if not self._models_available:
            logger.warning(
                "One or more ONNX models unavailable — liveness uses heuristic fallback. "
                "Place .onnx files in backend/app/models/ for full accuracy."
            )

    # ─── Main Analysis Entry Point ────────────────────────────────────────────

    def analyze_frame(
        self, frame: np.ndarray
    ) -> tuple[float, float, float, Optional[np.ndarray]]:
        """
        Analyze a single preprocessed camera frame for liveness.

        Returns:
            (composite_score, texture_score, depth_score, face_region)
            Scores: 0–100. composite_score < 50 → SPOOF DETECTED.
        """
        # Detect and crop face region
        face_region = self._detect_face(frame)
        if face_region is None:
            return 0.0, 0.0, 0.0, None

        if self._models_available:
            try:
                texture_score = self._run_mobilenet(face_region)
            except Exception as e:
                logger.error("MobileNetV3 run failed, using heuristic fallback", error=str(e))
                texture_score = self._heuristic_texture_score(face_region)

            try:
                depth_score = self._run_midas(frame)
            except Exception as e:
                logger.error("MiDaS run failed, using heuristic fallback", error=str(e))
                depth_score = self._heuristic_depth_score(frame)
        else:
            texture_score = self._heuristic_texture_score(face_region)
            depth_score = self._heuristic_depth_score(frame)

        # Weighted composite: texture 60%, depth 40%
        composite = texture_score * 0.60 + depth_score * 0.40
        return composite, texture_score, depth_score, face_region

    # ─── MobileNetV3 Texture Classifier ──────────────────────────────────────

    def _run_mobilenet(self, face_image: np.ndarray) -> float:
        """
        Run MobileNetV3 texture anti-spoofing model.
        Returns score 0–100 (higher = more likely real face).
        """
        input_name = self._mobilenet_session.get_inputs()[0].name
        tensor = self._preprocess_for_mobilenet(face_image)

        outputs = self._mobilenet_session.run(None, {input_name: tensor})
        logits = outputs[0][0]  # shape: (2,) → [fake_prob, real_prob]

        # Apply softmax
        exp_logits = np.exp(logits - np.max(logits))
        probs = exp_logits / exp_logits.sum()
        real_prob = float(probs[1]) if len(probs) > 1 else float(probs[0])
        return real_prob * 100.0

    def _preprocess_for_mobilenet(self, face_image: np.ndarray) -> np.ndarray:
        """Normalize face image to MobileNetV3 input format."""
        resized = cv2.resize(face_image, self.MOBILENET_INPUT_SIZE, interpolation=cv2.INTER_LANCZOS4)
        rgb = cv2.cvtColor(resized, cv2.COLOR_BGR2RGB).astype(np.float32) / 255.0
        # ImageNet normalization
        mean = np.array([0.485, 0.456, 0.406], dtype=np.float32)
        std = np.array([0.229, 0.224, 0.225], dtype=np.float32)
        normalized = (rgb - mean) / std
        # NCHW format
        return np.expand_dims(normalized.transpose(2, 0, 1), axis=0)

    # ─── MiDaS Depth Estimation ───────────────────────────────────────────────

    def _run_midas(self, frame: np.ndarray) -> float:
        """
        Run MiDaS INT8 depth estimation.
        Flat depth maps (∇D ≈ 0) indicate presentation attacks (printed photos, screens).
        Returns score 0–100.
        """
        input_name = self._midas_session.get_inputs()[0].name
        tensor = self._preprocess_for_midas(frame)

        outputs = self._midas_session.run(None, {input_name: tensor})
        depth_map = outputs[0][0]  # shape: (H, W)

        return self._depth_gradient_score(depth_map)

    def _preprocess_for_midas(self, frame: np.ndarray) -> np.ndarray:
        """Normalize frame to MiDaS input format."""
        resized = cv2.resize(frame, self.MIDAS_INPUT_SIZE, interpolation=cv2.INTER_CUBIC)
        rgb = cv2.cvtColor(resized, cv2.COLOR_BGR2RGB).astype(np.float32) / 255.0
        mean = np.array([0.485, 0.456, 0.406], dtype=np.float32)
        std = np.array([0.229, 0.224, 0.225], dtype=np.float32)
        normalized = (rgb - mean) / std
        return np.expand_dims(normalized.transpose(2, 0, 1), axis=0)

    def _depth_gradient_score(self, depth_map: np.ndarray) -> float:
        """
        Compute spatial gradient magnitude from depth map.
        Real 3D faces have high ∇D variance; flat presentations have ∇D ≈ 0.
        """
        norm = (depth_map - depth_map.min()) / (depth_map.max() - depth_map.min() + 1e-8)
        grad_x = np.gradient(norm, axis=1)
        grad_y = np.gradient(norm, axis=0)
        gradient_magnitude = np.sqrt(grad_x**2 + grad_y**2)
        mean_gradient = gradient_magnitude.mean()
        # Calibrated: real faces typically > 0.04, flat media < 0.015
        score = np.clip((mean_gradient - 0.010) / (0.060 - 0.010) * 100, 0, 100)
        return float(score)

    # ─── Heuristic Fallbacks (no ONNX models) ────────────────────────────────

    def _heuristic_texture_score(self, face_image: np.ndarray) -> float:
        """
        Heuristic texture-based liveness using LBP-like features.
        Less accurate than MobileNetV3 but works without ONNX models.
        """
        gray = cv2.cvtColor(face_image, cv2.COLOR_BGR2GRAY)
        # Local variance as texture complexity proxy
        local_var = cv2.Laplacian(gray, cv2.CV_64F).var()
        # Calibrated range: real faces > 200, prints/screens < 50
        score = np.clip((local_var - 30) / (400 - 30) * 100, 0, 100)
        return float(score)

    def _heuristic_depth_score(self, frame: np.ndarray) -> float:
        """
        Heuristic depth estimation using multi-scale gradient analysis.
        """
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY).astype(np.float32)
        sobelx = cv2.Sobel(gray, cv2.CV_64F, 1, 0, ksize=3)
        sobely = cv2.Sobel(gray, cv2.CV_64F, 0, 1, ksize=3)
        magnitude = np.sqrt(sobelx**2 + sobely**2)
        # Variance of gradient magnitude — real faces have high spatial variation
        variance = magnitude.var()
        score = np.clip((variance - 1000) / (50000 - 1000) * 100, 0, 100)
        return float(score)

    # ─── Face Detection ───────────────────────────────────────────────────────

    def _detect_face(self, frame: np.ndarray) -> Optional[np.ndarray]:
        """Detect and crop the primary face from the frame."""
        cascade = cv2.CascadeClassifier(
            cv2.data.haarcascades + "haarcascade_frontalface_default.xml"
        )
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        faces = cascade.detectMultiScale(gray, scaleFactor=1.1, minNeighbors=5, minSize=(48, 48))

        if len(faces) == 0:
            return None

        x, y, w, h = max(faces, key=lambda f: f[2] * f[3])
        face = frame[y:y+h, x:x+w]
        if face is None or face.size == 0 or face.shape[0] == 0 or face.shape[1] == 0:
            return None
        return cv2.resize(face, self.MOBILENET_INPUT_SIZE, interpolation=cv2.INTER_LANCZOS4)
