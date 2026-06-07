"""
ArcFace vector distance metric operations for VeriVote-AI
512-dimensional face embedding extraction and cosine similarity matching
"""
import numpy as np
import cv2
import structlog
from pathlib import Path
from typing import Optional

logger = structlog.get_logger()

_ort = None


def _get_ort():
    global _ort
    if _ort is None:
        import onnxruntime as ort
        _ort = ort
    return _ort


class FaceRecognitionEngine:
    """
    ArcFace-based face recognition using 512-dimensional embeddings.
    Performs cosine similarity for 1:1 verification (live face vs ID photo)
    and supports 1:N database search via pgvector.
    """

    ARCFACE_INPUT_SIZE = (112, 112)
    EMBEDDING_DIM = 512
    ARCFACE_MEAN = 127.5
    ARCFACE_STD = 127.5

    def __init__(self, model_path: str):
        self.model_path = model_path
        self._session = None
        self._model_available = False
        self._try_load_model()

    def _try_load_model(self):
        if not Path(self.model_path).exists():
            logger.warning(
                "ArcFace model not found — recognition uses PCA heuristic fallback",
                path=self.model_path,
            )
            return

        ort = _get_ort()
        opts = ort.SessionOptions()
        opts.intra_op_num_threads = 2
        opts.inter_op_num_threads = 2

        try:
            self._session = ort.InferenceSession(
                self.model_path,
                sess_options=opts,
                providers=["CPUExecutionProvider"],
            )
            self._model_available = True
            logger.info("ArcFace 512D model loaded", path=self.model_path)
        except Exception as e:
            logger.warning("ArcFace load failed — heuristic fallback active", error=str(e))

    # ─── Embedding Extraction ─────────────────────────────────────────────────

    def extract_embedding(self, face_image: np.ndarray) -> Optional[list[float]]:
        """
        Extract a 512-dimensional face embedding from a face image.

        Args:
            face_image: BGR face crop (any size — will be resized internally)

        Returns:
            L2-normalized embedding vector, or None if face not usable.
        """
        if face_image is None or face_image.size == 0:
            return None

        if self._model_available:
            try:
                return self._run_arcface(face_image)
            except Exception as e:
                logger.error("ArcFace run failed, using heuristic fallback", error=str(e))
                return self._heuristic_embedding(face_image)
        else:
            return self._heuristic_embedding(face_image)

    def _run_arcface(self, face_image: np.ndarray) -> Optional[list[float]]:
        """Run ArcFace ONNX model to extract 512D embedding."""
        tensor = self._preprocess(face_image)
        input_name = self._session.get_inputs()[0].name
        outputs = self._session.run(None, {input_name: tensor})
        embedding = outputs[0][0]  # shape: (512,)
        # L2 normalize
        norm = np.linalg.norm(embedding)
        if norm < 1e-6:
            return None
        normalized = embedding / norm
        return normalized.tolist()

    def _preprocess(self, face_image: np.ndarray) -> np.ndarray:
        """Preprocess face image for ArcFace input."""
        resized = cv2.resize(face_image, self.ARCFACE_INPUT_SIZE, interpolation=cv2.INTER_LANCZOS4)
        rgb = cv2.cvtColor(resized, cv2.COLOR_BGR2RGB).astype(np.float32)
        normalized = (rgb - self.ARCFACE_MEAN) / self.ARCFACE_STD
        # NCHW
        return np.expand_dims(normalized.transpose(2, 0, 1), axis=0)

    def _heuristic_embedding(self, face_image: np.ndarray) -> list[float]:
        """
        Heuristic 512D embedding when ArcFace model is unavailable.
        Uses DCT coefficients + color histograms as surrogate features.
        NOT suitable for production — use ArcFace ONNX for real deployments.
        """
        resized = cv2.resize(face_image, self.ARCFACE_INPUT_SIZE)
        gray = cv2.cvtColor(resized, cv2.COLOR_BGR2GRAY).astype(np.float32) / 255.0

        # DCT features (256)
        dct = cv2.dct(gray)
        zigzag = self._zigzag(dct, 256)

        # Color histogram features (256)
        hist_features = []
        for channel in range(3):
            hist = cv2.calcHist([resized], [channel], None, [64], [0, 256])
            hist_features.extend(hist.flatten().tolist())
        hist_features = hist_features[:256]

        combined = np.array(zigzag + hist_features, dtype=np.float32)
        norm = np.linalg.norm(combined)
        if norm < 1e-6:
            return [0.0] * self.EMBEDDING_DIM
        return (combined / norm).tolist()

    def _zigzag(self, matrix: np.ndarray, n: int) -> list[float]:
        """Extract first n elements from DCT matrix in zigzag order."""
        h, w = matrix.shape
        result = []
        for d in range(h + w - 1):
            if d % 2 == 0:
                r, c = min(d, h - 1), max(0, d - h + 1)
                while r >= 0 and c < w:
                    result.append(float(matrix[r, c]))
                    r -= 1
                    c += 1
            else:
                r, c = max(0, d - w + 1), min(d, w - 1)
                while r < h and c >= 0:
                    result.append(float(matrix[r, c]))
                    r += 1
                    c -= 1
            if len(result) >= n:
                break
        return result[:n]

    # ─── Similarity Metrics ───────────────────────────────────────────────────

    @staticmethod
    def cosine_similarity(emb1: list[float], emb2: list[float]) -> float:
        """
        Compute cosine similarity between two L2-normalized embeddings.
        Range: -1 to 1 (1 = identical, 0 = orthogonal, -1 = opposite)
        """
        a = np.array(emb1, dtype=np.float32)
        b = np.array(emb2, dtype=np.float32)
        dot = np.dot(a, b)
        norm_a = np.linalg.norm(a)
        norm_b = np.linalg.norm(b)
        if norm_a < 1e-6 or norm_b < 1e-6:
            return 0.0
        return float(dot / (norm_a * norm_b))

    @staticmethod
    def euclidean_distance(emb1: list[float], emb2: list[float]) -> float:
        """Compute L2 distance between two embeddings."""
        a = np.array(emb1, dtype=np.float32)
        b = np.array(emb2, dtype=np.float32)
        return float(np.linalg.norm(a - b))

    def is_same_person(
        self,
        emb1: list[float],
        emb2: list[float],
        threshold: float = 0.65,
    ) -> tuple[bool, float]:
        """
        Determine if two embeddings belong to the same person.
        Returns (is_match, similarity_score).
        """
        score = self.cosine_similarity(emb1, emb2)
        return score >= threshold, score
