"""
Detektimi hibrid: OpenCV (krahasimi para/pas) + modeli i trajnuar (YOLO).

Pse hibrid?
  * OpenCV e di KU ka ndryshuar vetura mes marrjes dhe kthimit, por jo ÇFARË është ndryshimi
    (gërvishtje? apo pluhur/reflektim?) dhe i humbet gropat e buta.
  * Modeli e njeh dëmin edhe në një foto të vetme (edhe gropat), por NUK e di nëse dëmi
    ishte aty edhe para marrjes – pa krahasim do ta faturonte klientin për dëme të vjetra.

Rregullat e kombinimit (të dyja fotot janë në të njëjtin kuadër, sepse fotoja e kthimit
është drejtuar mbi foton e marrjes):
  1. Zona e OpenCV + modeli sheh dëm në të njëjtin vend  -> "BOTH": besueshmëri më e lartë,
     merr llojin e dëmit nga modeli (scratch, dent ...).
  2. Zona e OpenCV pa dëm sipas modelit                  -> mbetet, me besueshmëri pak më të ulët
     (modeli nuk sheh gjithçka; vendos njeriu).
  3. Modeli sheh dëm të ri që OpenCV nuk e gjeti          -> shtohet si "MODEL", por VETËM nëse
     i njëjti dëm nuk shihet edhe në foton e marrjes (pra është i ri) dhe me besueshmëri të lartë.
Ky modul është logjikë e pastër (pa model), prandaj testohet lehtë.
"""
from dataclasses import dataclass

# klasat e datasetit CarDD -> ashpërsia minimale e riparimit
CLASS_SEVERITY = {
    "scratch": "MINOR",
    "dent": "MODERATE",
    "crack": "MODERATE",
    "tire_flat": "MODERATE",
    "glass_shatter": "SEVERE",
    "lamp_broken": "SEVERE",
}
SEVERITY_ORDER = ["MINOR", "MODERATE", "SEVERE"]

MATCH_OVERLAP = 0.3         # sa duhet të mbivendosen kutia e OpenCV dhe e modelit që të jenë "i njëjti dëm"
PREEXISTING_IOU = 0.3       # dëmi i modelit që shihet edhe para marrjes = dëm i vjetër
MODEL_ONLY_MIN_CONF = 0.55  # dëmet që i gjen VETËM modeli duhet të jenë shumë të sigurta
UNCONFIRMED_FACTOR = 0.8    # zona e OpenCV që modeli nuk e konfirmon


@dataclass
class Detection:
    """Një dëm i gjetur nga modeli në një foto: kutia (piksel), klasa dhe besueshmëria 0..1."""
    x: int
    y: int
    w: int
    h: int
    label: str
    confidence: float


def _intersection(a, b) -> int:
    x0, y0 = max(a.x, b.x), max(a.y, b.y)
    x1, y1 = min(a.x + a.w, b.x + b.w), min(a.y + a.h, b.y + b.h)
    return max(0, x1 - x0) * max(0, y1 - y0)


def overlap(a, b) -> float:
    """Pjesa e kutisë më të vogël që mbulohet nga tjetra (0..1). Mirë për kuti me madhësi të ndryshme."""
    smaller = min(a.w * a.h, b.w * b.h)
    return _intersection(a, b) / smaller if smaller else 0.0


def iou(a, b) -> float:
    inter = _intersection(a, b)
    union = a.w * a.h + b.w * b.h - inter
    return inter / union if union else 0.0


def stronger(severity_a: str, severity_b: str) -> str:
    return max(severity_a, severity_b, key=SEVERITY_ORDER.index)


def is_preexisting(det: Detection, before: list[Detection]) -> bool:
    return any(b.label == det.label and iou(det, b) >= PREEXISTING_IOU for b in before)


def combine(regions: list, before: list[Detection], after: list[Detection], image_area: int, make_region) -> list:
    """
    regions     – zonat e OpenCV (DamageRegion), në kuadrin e fotos së marrjes
    before      – zbulimet e modelit në foton e marrjes
    after       – zbulimet e modelit në foton e kthimit (të drejtuar)
    make_region – funksion që krijon një DamageRegion të ri për dëmet që i gjen vetëm modeli
    """
    new_damage = [d for d in after if not is_preexisting(d, before)]
    used: set[int] = set()

    for region in regions:
        matches = [(i, d) for i, d in enumerate(new_damage) if overlap(region, d) >= MATCH_OVERLAP]
        if matches:
            i, best = max(matches, key=lambda m: m[1].confidence)
            used.update(i for i, _ in matches)
            region.source = "BOTH"
            region.damage_type = best.label
            region.confidence = round(min(0.99, max(region.confidence, best.confidence) + 0.1), 3)
            region.severity = stronger(region.severity, CLASS_SEVERITY.get(best.label, "MINOR"))
        else:
            region.source = "OPENCV"
            region.confidence = round(region.confidence * UNCONFIRMED_FACTOR, 3)

    for i, det in enumerate(new_damage):
        if i in used or det.confidence < MODEL_ONLY_MIN_CONF:
            continue
        if any(overlap(det, r) >= MATCH_OVERLAP for r in regions):
            continue
        area_percent = round(100.0 * det.w * det.h / image_area, 3)
        regions.append(make_region(det, area_percent, CLASS_SEVERITY.get(det.label, "MINOR")))
    return regions
