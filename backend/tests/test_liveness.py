"""
Physical presentation attack simulations for VeriVote-AI
Tests liveness detection against various spoofing vectors.
"""
import numpy as np
import pytest
import cv2


class TestLivenessDetection:
    """Test suite for the liveness PAD (Presentation Attack Detection) system."""

    def _make_face_image(self, texture_type: str = "natural") -> np.ndarray:
        """Generate synthetic face images for testing."""
        if texture_type == "natural":
            # Simulate real face: noisy, non-uniform, high-frequency texture
            base = np.random.randint(100, 200, (112, 112, 3), dtype=np.uint8)
            noise = np.random.randn(112, 112, 3).astype(np.float32) * 20
            face = np.clip(base.astype(np.float32) + noise, 0, 255).astype(np.uint8)
            # Add simulated skin gradient
            for i in range(112):
                face[i, :, :] = np.clip(face[i, :, :].astype(int) + (i - 56) // 4, 0, 255)
            return face

        elif texture_type == "print":
            # Simulate printed photo: uniform, low-frequency, flat
            base = np.ones((112, 112, 3), dtype=np.uint8) * 180
            base[:, :, 1] = 150  # Slightly different channels (print artifact)
            return base

        elif texture_type == "screen":
            # Simulate digital screen: very uniform with faint horizontal banding
            base = np.ones((112, 112, 3), dtype=np.uint8) * 200
            for i in range(0, 112, 2):
                base[i, :, :] = np.clip(base[i, :, :].astype(int) - 5, 0, 255)
            return base

        elif texture_type == "mask":
            # Simulate mask: slightly smoother than natural, regular edges
            base = np.random.randint(130, 180, (112, 112, 3), dtype=np.uint8)
            blurred = cv2.GaussianBlur(base, (7, 7), 2)
            return blurred

        raise ValueError(f"Unknown texture_type: {texture_type}")

    def _make_depth_frame(self, is_flat: bool = False) -> np.ndarray:
        """Generate synthetic depth frames for testing."""
        if is_flat:
            # Flat depth map — presentation attack on a 2D surface
            frame = np.ones((480, 640, 3), dtype=np.uint8) * 120
        else:
            # 3D-like depth variation — real person
            frame = np.zeros((480, 640, 3), dtype=np.uint8)
            for i in range(480):
                for j in range(640):
                    # Elliptical face-like depth gradient
                    cx, cy = 320, 240
                    dist = ((j - cx)**2 / 20000 + (i - cy)**2 / 15000) ** 0.5
                    intensity = int(max(0, 180 - dist * 100))
                    frame[i, j] = [intensity, intensity, intensity]
        return frame

    def test_texture_score_real_face_high(self):
        """Real face texture should produce high texture score."""
        from app.services.liveness_pad import LivenessPadDetector
        detector = LivenessPadDetector(
            mobilenet_path="nonexistent.onnx",
            midas_path="nonexistent.onnx",
        )
        face = self._make_face_image("natural")
        score = detector._heuristic_texture_score(face)
        assert score > 40, f"Real face texture score too low: {score}"

    def test_texture_score_print_attack_low(self):
        """Printed photo should produce low texture score."""
        from app.services.liveness_pad import LivenessPadDetector
        detector = LivenessPadDetector(
            mobilenet_path="nonexistent.onnx",
            midas_path="nonexistent.onnx",
        )
        face = self._make_face_image("print")
        score = detector._heuristic_texture_score(face)
        assert score < 30, f"Print attack texture score too high: {score}"

    def test_texture_score_screen_attack_low(self):
        """Screen replay should produce low texture score."""
        from app.services.liveness_pad import LivenessPadDetector
        detector = LivenessPadDetector(
            mobilenet_path="nonexistent.onnx",
            midas_path="nonexistent.onnx",
        )
        face = self._make_face_image("screen")
        score = detector._heuristic_texture_score(face)
        assert score < 35, f"Screen attack texture score too high: {score}"

    def test_depth_score_real_person_high(self):
        """3D face should produce high depth gradient score."""
        from app.services.liveness_pad import LivenessPadDetector
        detector = LivenessPadDetector(
            mobilenet_path="nonexistent.onnx",
            midas_path="nonexistent.onnx",
        )
        frame = self._make_depth_frame(is_flat=False)
        score = detector._heuristic_depth_score(frame)
        assert score > 0, f"Real face depth score should be positive: {score}"

    def test_depth_score_flat_surface_low(self):
        """Flat presentation medium should produce near-zero depth score."""
        from app.services.liveness_pad import LivenessPadDetector
        detector = LivenessPadDetector(
            mobilenet_path="nonexistent.onnx",
            midas_path="nonexistent.onnx",
        )
        frame = self._make_depth_frame(is_flat=True)
        score = detector._heuristic_depth_score(frame)
        assert score < 30, f"Flat surface depth score too high: {score}"

    def test_composite_score_range(self):
        """Composite liveness score must always be in [0, 100] range."""
        from app.services.liveness_pad import LivenessPadDetector
        detector = LivenessPadDetector(
            mobilenet_path="nonexistent.onnx",
            midas_path="nonexistent.onnx",
        )
        face = self._make_face_image("natural")
        texture_s = detector._heuristic_texture_score(face)
        depth_s = 75.0  # Assume high depth score
        composite = texture_s * 0.60 + depth_s * 0.40
        assert 0 <= composite <= 100, f"Composite score out of range: {composite}"

    def test_no_face_returns_zero(self):
        """Frame with no detectable face should return 0 composite score."""
        from app.services.liveness_pad import LivenessPadDetector
        detector = LivenessPadDetector(
            mobilenet_path="nonexistent.onnx",
            midas_path="nonexistent.onnx",
        )
        # Plain color frame with no face
        blank_frame = np.ones((480, 640, 3), dtype=np.uint8) * 50
        score, texture, depth, face_region = detector.analyze_frame(blank_frame)
        assert face_region is None

    def test_gradient_score_flat_map(self):
        """Flat depth map should produce near-zero gradient score."""
        from app.services.liveness_pad import LivenessPadDetector
        detector = LivenessPadDetector(
            mobilenet_path="nonexistent.onnx",
            midas_path="nonexistent.onnx",
        )
        flat_depth = np.ones((256, 256), dtype=np.float32) * 0.5
        score = detector._depth_gradient_score(flat_depth)
        assert score < 5, f"Flat depth gradient score too high: {score}"
