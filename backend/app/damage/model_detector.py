"""
Modeli i trajnuar për detektimin e dëmtimeve (YOLO, librari "ultralytics").

Modeli trajnohet një herë (shih backend/training/README.md), skedari i peshave ruhet te
backend/models/damage-yolo.pt dhe aktivizohet në .env:

    DAMAGE_MODEL=on            # on | off | auto (auto = përdoret nëse skedari ekziston)
    DAMAGE_MODEL_PATH=models/damage-yolo.pt
    DAMAGE_MODEL_CONF=0.35

Nëse librari ose skedari mungon, sistemi punon si më parë vetëm me OpenCV.
"""
import logging
from pathlib import Path

import numpy as np

from .. import config
from .hybrid import Detection

log = logging.getLogger(__name__)

_model = None
_load_failed = False


def _weights() -> Path:
    path = Path(config.DAMAGE_MODEL_PATH)
    return path if path.is_absolute() else config.BACKEND_DIR / path


def enabled() -> bool:
    if config.DAMAGE_MODEL == "off":
        return False
    return config.DAMAGE_MODEL == "on" or _weights().exists()


def _load():
    global _model, _load_failed
    if _model is not None or _load_failed:
        return _model
    try:
        from ultralytics import YOLO    # importohet vetëm kur duhet (libraria është e madhe)
        if not _weights().exists():
            raise FileNotFoundError(_weights())
        _model = YOLO(str(_weights()))
        log.info("Damage model loaded: %s (classes: %s)", _weights().name, list(_model.names.values()))
    except Exception as error:      # mungon libraria/skedari -> vazhdohet vetëm me OpenCV
        _load_failed = True
        log.warning("Damage model not available (%s) – using OpenCV only.", error)
    return _model


def status() -> dict:
    """Për /api/health: a është modeli aktiv dhe cilat klasa njeh."""
    if not enabled():
        return {"enabled": False}
    model = _load()
    return {"enabled": model is not None, "weights": _weights().name,
            "classes": list(model.names.values()) if model else []}


def detect(image_bgr: np.ndarray) -> list[Detection]:
    """Dëmtimet në një foto (BGR, si nga OpenCV). Bosh nëse modeli nuk është i disponueshëm."""
    model = _load() if enabled() else None
    if model is None:
        return []
    result = model.predict(image_bgr, conf=config.DAMAGE_MODEL_CONF, verbose=False)[0]
    detections = []
    for (x0, y0, x1, y1), cls, conf in zip(result.boxes.xyxy.tolist(), result.boxes.cls.tolist(), result.boxes.conf.tolist()):
        label = str(model.names[int(cls)]).lower().replace(" ", "_").replace("-", "_")
        detections.append(Detection(int(x0), int(y0), int(x1 - x0), int(y1 - y0), label, round(float(conf), 3)))
    return detections
