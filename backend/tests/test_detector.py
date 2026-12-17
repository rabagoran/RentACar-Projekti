"""Detektimi i dëmtimeve me OpenCV (pa server dhe pa bazë)."""
import cv2
import numpy as np

from app.damage import detector
from conftest import DEMO


def test_same_photo_has_no_damage(tmp_path):
    result = detector.analyze(DEMO / "para" / "FRONT.jpg", DEMO / "para" / "FRONT.jpg")
    assert result.regions == []
    assert result.alignment_quality > 0.5


def test_demo_damage_is_found():
    result = detector.analyze(DEMO / "para" / "FRONT.jpg", DEMO / "pas" / "FRONT.jpg")
    assert result.regions, "the scratch and the paint damage on the demo photo must be found"
    assert all(r.severity in detector.REPAIR_COST_EUR for r in result.regions)


def test_a_different_side_without_damage_stays_clean():
    """Ana e djathtë në demo është fotografuar nga kënd tjetër dhe me dritë tjetër, pa dëm."""
    result = detector.analyze(DEMO / "para" / "RIGHT.jpg", DEMO / "pas" / "RIGHT.jpg")
    assert result.regions == []


def test_global_light_change_is_not_damage(tmp_path):
    before = cv2.imread(str(DEMO / "para" / "FRONT.jpg"))
    darker = np.clip(before.astype(np.float32) * 0.75, 0, 255).astype(np.uint8)   # 25% më errët
    path = tmp_path / "darker.jpg"
    cv2.imwrite(str(path), darker)
    assert detector.analyze(DEMO / "para" / "FRONT.jpg", path).regions == []


def test_visuals_are_saved(tmp_path):
    result = detector.analyze(DEMO / "para" / "FRONT.jpg", DEMO / "pas" / "FRONT.jpg", tmp_path / "analysis_FRONT")
    for path in (result.annotated_path, result.heatmap_path, result.before_path, result.aligned_path):
        assert path and cv2.imread(path) is not None
