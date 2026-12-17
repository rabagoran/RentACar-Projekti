"""
Detektimi i dëmtimeve duke krahasuar foton PARA marrjes me foton PAS kthimit të veturës.

Hapat e algoritmit:
  1. Normalizimi i madhësisë   – të dyja fotot zvogëlohen në të njëjtën gjerësi.
  2. Drejtimi (alignment)      – gjenden pika karakteristike (ORB) në të dyja fotot,
                                 lidhen mes vete dhe llogaritet homografia (RANSAC).
                                 Kështu fotoja "pas" rrotullohet/zhvendoset që të
                                 përputhet me foton "para", edhe nëse punonjësi e ka
                                 bërë foton nga një kënd paksa ndryshe.
  3. Barazimi i ndriçimit      – ngjyrat e fotos "pas" (në hapësirën LAB) përshtaten
                                 me ato të fotos "para", së pari për gjithë foton e pastaj
                                 LOKALISHT në zona 60×60 px (dielli/hija nuk janë dëm).
  4. Harta e ndryshimeve       – kombinohet struktura e SSIM-it pa termin e ndriçimit
                                 (gërvishtje, gropa) me Delta-E ku ndriçimi peshon më pak
                                 (boja e hequr). Të dyja lejojnë 2 px gabim drejtimi.
  5. Segmentimi                – pragu, operacionet morfologjike dhe konturet japin
                                 zonat e dyshimta si kuti (bounding boxes). Zonat mbi
                                 12% të fotos injorohen (dritë/kënd, jo dëm).

Saktësia matet me test_detektimi.py (28 foto reale, kënd/dritë/hije/zhurmë të ndryshme).
  6. Klasifikimi               – çdo zonë merr ashpërsinë (MINOR/MODERATE/SEVERE),
                                 besueshmërinë dhe koston e përafërt të riparimit.

  7. Modeli i trajnuar (opsional) – nëse ekziston backend/models/damage-yolo.pt, zonat
                                 kombinohen me zbulimet e modelit (shih hybrid.py).

Rezultati shqyrtohet gjithmonë nga administratori (human-in-the-loop).
"""
from dataclasses import dataclass, asdict, field
from pathlib import Path

import cv2
import numpy as np

WORK_WIDTH = 1200          # gjerësia në të cilën krahasohen fotot
SCORE_THRESHOLD = 0.38     # sa "ndryshim" duhet që një pixel të konsiderohet i dyshimtë
MIN_REGION_AREA = 0.0006   # zona më e vogël (si pjesë e fotos) që raportohet
BORDER_IGNORE = 0.03       # skajet e fotos injorohen (aty drejtimi është më pak i saktë)
MAX_REGIONS = 8
MIN_CONFIDENCE = 0.62    # zonat me besueshmëri më të ulët janë zakonisht zhurmë/hije
MAX_REGION_AREA = 0.12   # zonat më të mëdha se kjo pjesë e fotos janë dritë/kënd, jo dëm
LIGHT_CELL = 60          # madhësia (piksel) e zonave për korrigjimin lokal të dritës
SHIFT_TOLERANCE = 2      # sa piksel gabim drejtimi tolerohet (skajet e veturës)
# te krahasimi i ngjyrës, ndriçimi (L) peshon më pak se toni (a, b): hijet e ndryshojnë kryesisht L
LAB_WEIGHTS = np.float32([0.5, 1.0, 1.0])

REPAIR_COST_EUR = {"MINOR": 80, "MODERATE": 220, "SEVERE": 550}


@dataclass
class DamageRegion:
    x: int
    y: int
    w: int
    h: int
    area_percent: float
    confidence: float
    severity: str
    estimated_cost: float
    damage_type: str | None = None   # nga modeli: scratch, dent, crack ...
    source: str = "OPENCV"           # OPENCV | MODEL | BOTH – kush e gjeti zonën


@dataclass
class AnalysisResult:
    regions: list[DamageRegion]
    alignment_quality: float
    warnings: list[str] = field(default_factory=list)
    annotated_path: str | None = None
    heatmap_path: str | None = None
    before_path: str | None = None
    aligned_path: str | None = None

    def to_dict(self) -> dict:
        data = asdict(self)
        data["regions"] = [asdict(r) for r in self.regions]
        return data


def _load(path: str | Path) -> np.ndarray:
    image = cv2.imread(str(path), cv2.IMREAD_COLOR)
    if image is None:
        raise ValueError(f"Cannot read image: {path}")
    return image


def _resize(image: np.ndarray, width: int, height: int | None = None) -> np.ndarray:
    if height is None:
        height = round(image.shape[0] * width / image.shape[1])
    return cv2.resize(image, (width, height), interpolation=cv2.INTER_AREA)


def align(before: np.ndarray, after: np.ndarray) -> tuple[np.ndarray, np.ndarray, float]:
    """Kthen foton 'pas' të drejtuar sipas fotos 'para', maskën e pikselëve të vlefshëm dhe cilësinë 0..1."""
    h, w = before.shape[:2]
    fallback = (_resize(after, w, h), np.full((h, w), 255, np.uint8), 0.0)

    orb = cv2.ORB_create(nfeatures=6000)
    kp1, des1 = orb.detectAndCompute(cv2.cvtColor(before, cv2.COLOR_BGR2GRAY), None)
    kp2, des2 = orb.detectAndCompute(cv2.cvtColor(after, cv2.COLOR_BGR2GRAY), None)
    if des1 is None or des2 is None or len(kp1) < 20 or len(kp2) < 20:
        return fallback

    pairs = cv2.BFMatcher(cv2.NORM_HAMMING).knnMatch(des2, des1, k=2)
    good = [p[0] for p in pairs if len(p) == 2 and p[0].distance < 0.75 * p[1].distance]
    if len(good) < 15:
        return fallback

    src = np.float32([kp2[m.queryIdx].pt for m in good]).reshape(-1, 1, 2)
    dst = np.float32([kp1[m.trainIdx].pt for m in good]).reshape(-1, 1, 2)
    homography, inlier_mask = cv2.findHomography(src, dst, cv2.RANSAC, 4.0)
    if homography is None:
        return fallback

    inliers = int(inlier_mask.sum())
    det = np.linalg.det(homography[:2, :2])
    if inliers < 12 or not 0.3 < det < 3.0:   # transformim i pabesueshëm
        return fallback

    warped = cv2.warpPerspective(after, homography, (w, h), flags=cv2.INTER_LINEAR)
    valid = cv2.warpPerspective(np.full(after.shape[:2], 255, np.uint8), homography, (w, h))
    valid = cv2.erode(valid, np.ones((15, 15), np.uint8))
    quality = min(1.0, inliers / 150) * (inliers / len(good))
    return warped, valid, round(float(quality), 3)


def _match_colors(source_lab: np.ndarray, reference_lab: np.ndarray, mask: np.ndarray) -> np.ndarray:
    """Përshtat mesataren dhe devijimin e çdo kanali LAB (heq ndryshimet globale të dritës)."""
    out = source_lab.astype(np.float32)
    ref = reference_lab.astype(np.float32)
    m = mask > 0
    for c in range(3):
        s_mean, s_std = out[..., c][m].mean(), out[..., c][m].std() + 1e-6
        r_mean, r_std = ref[..., c][m].mean(), ref[..., c][m].std() + 1e-6
        out[..., c] = (out[..., c] - s_mean) * (r_std / s_std) + r_mean
    return np.clip(out, 0, 255)


def _match_local_light(after_lab: np.ndarray, before_lab: np.ndarray, mask: np.ndarray) -> np.ndarray:
    """
    Korrigjimi LOKAL i dritës (hijet). Drita ndryshon butë nëpër foto (hija e ndërtesës, e resë),
    ndërsa dëmtimi është i vogël dhe me skaje të qarta. Prandaj krahasohet ndriçimi mesatar i
    çdo zone të madhe (LIGHT_CELL × LIGHT_CELL piksel) dhe fotoja "pas" ndriçohet/errësohet aty ku duhet.
    Mesatarja llogaritet me medianë në rrjetë, që një dëmtim i vogël të mos e "zhvendosë" korrigjimin.
    """
    out = after_lab.astype(np.float32).copy()
    ref = before_lab.astype(np.float32)
    m = (mask > 0).astype(np.float32)
    h, w = mask.shape
    cell = LIGHT_CELL
    gh, gw = max(1, h // cell), max(1, w // cell)
    for c in range(3):
        grid = np.zeros((gh, gw), np.float32)
        for gy in range(gh):
            for gx in range(gw):
                ys, xs = slice(gy * cell, (gy + 1) * cell if gy < gh - 1 else h), slice(gx * cell, (gx + 1) * cell if gx < gw - 1 else w)
                sel = m[ys, xs] > 0
                if sel.sum() < 50:
                    continue
                grid[gy, gx] = np.median(ref[ys, xs, c][sel] - out[ys, xs, c][sel])
        correction = cv2.resize(grid, (w, h), interpolation=cv2.INTER_CUBIC)
        out[..., c] += cv2.GaussianBlur(correction, (0, 0), cell / 2)
    return np.clip(out, 0, 255)


def _structure_map(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """
    Pjesa 'kontrast-strukturë' e SSIM për çdo piksel; 1 = e njëjta strukturë, 0 = krejt ndryshe.
    Termi i ndriçimit të SSIM-it hiqet qëllimisht: një hije e ndryshon ndriçimin, jo strukturën,
    ndërsa gërvishtja dhe gropa e ndryshojnë strukturën.
    """
    a = a.astype(np.float32)
    b = b.astype(np.float32)
    c2 = (0.03 * 255) ** 2
    blur = lambda img: cv2.GaussianBlur(img, (11, 11), 1.5)
    mu_a, mu_b = blur(a), blur(b)
    var_a = np.maximum(blur(a * a) - mu_a ** 2, 0)
    var_b = np.maximum(blur(b * b) - mu_b ** 2, 0)
    cov = blur(a * b) - mu_a * mu_b
    cs = (2 * cov + c2) / (var_a + var_b + c2)
    return np.clip(cs, 0, 1)


def _shift_tolerant(diff_fn, before: np.ndarray, after: np.ndarray, radius: int) -> np.ndarray:
    """
    Ndryshimi minimal kur foto 'para' zhvendoset deri në `radius` piksel në çdo drejtim.
    Drejtimi i fotove nuk është kurrë i përsosur (vetura nuk është e rrafshët), dhe skajet e
    veturës (rrota, xhama) dalin si "ndryshim" vetëm pse janë 1–3 piksel larg. Një dëmtim i
    vërtetë mbetet ndryshim edhe pas zhvendosjes, ndaj nuk humbet.
    """
    best = diff_fn(before, after)
    for dy in (-radius, 0, radius):
        for dx in (-radius, 0, radius):
            if dx == 0 and dy == 0:
                continue
            M = np.float32([[1, 0, dx], [0, 1, dy]])
            shifted = cv2.warpAffine(before, M, (before.shape[1], before.shape[0]), borderMode=cv2.BORDER_REPLICATE)
            best = np.minimum(best, diff_fn(shifted, after))
    return best


def _severity(area_percent: float, confidence: float) -> str:
    level = 0 if area_percent < 0.4 else 1 if area_percent < 2.0 else 2
    if confidence > 0.75 and level < 2:
        level += 1
    return ("MINOR", "MODERATE", "SEVERE")[level]


def _merge_boxes(boxes: list[list[int]], gap: int) -> list[list[int]]:
    """Bashkon kutitë që mbivendosen ose janë shumë afër (p.sh. një gërvishtje e ndërprerë)."""
    merged = True
    while merged:
        merged = False
        out: list[list[int]] = []
        while boxes:
            x, y, w, h = boxes.pop()
            for other in boxes[:]:
                ox, oy, ow, oh = other
                if x - gap < ox + ow and ox - gap < x + w and y - gap < oy + oh and oy - gap < y + h:
                    nx, ny = min(x, ox), min(y, oy)
                    w, h = max(x + w, ox + ow) - nx, max(y + h, oy + oh) - ny
                    x, y = nx, ny
                    boxes.remove(other)
                    merged = True
            out.append([x, y, w, h])
        boxes = out
    return boxes


def analyze(before_path: str | Path, after_path: str | Path, output_prefix: str | Path | None = None,
            model=None) -> AnalysisResult:
    """model – funksion opsional foto_BGR -> list[Detection] (modeli i trajnuar, shih model_detector.py)."""
    before = _load(before_path)
    before = _resize(before, WORK_WIDTH)
    after = _load(after_path)
    after = _resize(after, WORK_WIDTH)
    h, w = before.shape[:2]

    aligned, valid, quality = align(before, after)
    warnings = []
    if quality == 0.0:
        warnings.append("The photos could not be aligned automatically – take the photo from the same angle as at pick-up.")
    elif quality < 0.25:
        warnings.append("Weak photo alignment; the result may contain false areas.")

    before_lab = cv2.cvtColor(before, cv2.COLOR_BGR2LAB)
    after_lab = _match_colors(cv2.cvtColor(aligned, cv2.COLOR_BGR2LAB), before_lab, valid)
    after_lab = _match_local_light(after_lab, before_lab, valid)

    # zbutja e lehtë heq zhurmën e kamerës (sidomos në hijet e errëta)
    before_s = cv2.GaussianBlur(before_lab.astype(np.float32), (5, 5), 0)
    after_s = cv2.GaussianBlur(after_lab.astype(np.float32), (5, 5), 0)
    structural = _shift_tolerant(
        lambda b, a: 1.0 - _structure_map(b[..., 0], a[..., 0]), before_s, after_s, SHIFT_TOLERANCE)
    delta_e = _shift_tolerant(
        lambda b, a: np.linalg.norm((b - a) * LAB_WEIGHTS, axis=2), before_s, after_s, SHIFT_TOLERANCE)
    color = np.clip(delta_e / 45.0, 0, 1)
    score = np.maximum(structural, color)
    score = cv2.GaussianBlur(score, (7, 7), 0)

    # injoro pjesët jashtë fotos së drejtuar dhe skajet
    score[valid == 0] = 0
    bx, by = int(w * BORDER_IGNORE), int(h * BORDER_IGNORE)
    score[:by, :] = score[-by:, :] = 0
    score[:, :bx] = score[:, -bx:] = 0

    mask = (score > SCORE_THRESHOLD).astype(np.uint8) * 255
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, np.ones((11, 11), np.uint8))

    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    min_area = MIN_REGION_AREA * w * h
    boxes = [list(cv2.boundingRect(c)) for c in contours if cv2.contourArea(c) >= min_area * 0.4]
    boxes = [b for b in boxes if b[2] * b[3] >= min_area]
    boxes = _merge_boxes(boxes, gap=int(0.015 * w))

    # një "dëmtim" që mbulon pjesë të madhe të fotos është ndryshim drite/këndi/sfondi, jo dëm
    too_big = [b for b in boxes if b[2] * b[3] > MAX_REGION_AREA * w * h]
    if too_big:
        boxes = [b for b in boxes if b not in too_big]
        warnings.append("A large area changed (light, shadow or angle) and was ignored – "
                        "if in doubt, retake the photo in similar light.")

    regions: list[DamageRegion] = []
    for x, y, bw, bh in boxes:
        roi_score = score[y:y + bh, x:x + bw]
        roi_mask = mask[y:y + bh, x:x + bw] > 0
        if not roi_mask.any():
            continue
        confidence = float(np.clip(roi_score[roi_mask].mean() * 1.25, 0, 0.99))
        if confidence < MIN_CONFIDENCE:
            continue
        area_percent = float(100.0 * roi_mask.sum() / (w * h))
        severity = _severity(area_percent, confidence)
        regions.append(DamageRegion(
            x=int(x), y=int(y), w=int(bw), h=int(bh),
            area_percent=round(area_percent, 3),
            confidence=round(confidence, 3),
            severity=severity,
            estimated_cost=float(REPAIR_COST_EUR[severity]),
        ))

    if model is not None:
        regions = _combine_with_model(regions, before, aligned, model)

    regions.sort(key=lambda r: r.confidence * r.area_percent, reverse=True)
    if len(regions) > MAX_REGIONS:
        warnings.append(
            f"{len(regions)} areas found – the background or angle probably changed a lot. Showing the {MAX_REGIONS} most significant."
        )
        regions = regions[:MAX_REGIONS]

    result = AnalysisResult(regions=regions, alignment_quality=quality, warnings=warnings)
    if output_prefix:
        _save_visuals(before, aligned, score, regions, Path(output_prefix), result)
    return result


def _combine_with_model(regions, before, aligned, model) -> list[DamageRegion]:
    from .hybrid import combine

    def make_region(det, area_percent, severity):
        return DamageRegion(x=det.x, y=det.y, w=det.w, h=det.h, area_percent=area_percent,
                            confidence=round(det.confidence, 3), severity=severity,
                            estimated_cost=float(REPAIR_COST_EUR[severity]), damage_type=det.label, source="MODEL")

    h, w = before.shape[:2]
    regions = combine(regions, model(before), model(aligned), w * h, make_region)
    for r in regions:
        r.estimated_cost = float(REPAIR_COST_EUR[r.severity])
    return regions


SEVERITY_COLORS = {"MINOR": (0, 200, 255), "MODERATE": (0, 120, 255), "SEVERE": (40, 40, 230)}


def _save_visuals(before, aligned, score, regions, prefix: Path, result: AnalysisResult) -> None:
    prefix.parent.mkdir(parents=True, exist_ok=True)

    annotated = aligned.copy()
    for i, r in enumerate(regions, 1):
        color = SEVERITY_COLORS[r.severity]
        cv2.rectangle(annotated, (r.x, r.y), (r.x + r.w, r.y + r.h), color, 3)
        label = f"#{i} {(r.damage_type or r.severity).replace('_', ' ')} {round(r.confidence * 100)}%"
        (tw, th), _ = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, 0.6, 2)
        ty = max(r.y - 8, th + 8)
        cv2.rectangle(annotated, (r.x, ty - th - 8), (r.x + tw + 10, ty + 4), color, -1)
        cv2.putText(annotated, label, (r.x + 5, ty - 2), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2)

    heat = cv2.applyColorMap((np.clip(score, 0, 1) * 255).astype(np.uint8), cv2.COLORMAP_JET)
    heatmap = cv2.addWeighted(aligned, 0.55, heat, 0.45, 0)

    paths = {
        "annotated_path": prefix.with_name(prefix.name + "_annotated.jpg"),
        "heatmap_path": prefix.with_name(prefix.name + "_heatmap.jpg"),
        "before_path": prefix.with_name(prefix.name + "_before.jpg"),
        "aligned_path": prefix.with_name(prefix.name + "_aligned.jpg"),
    }
    cv2.imwrite(str(paths["annotated_path"]), annotated, [cv2.IMWRITE_JPEG_QUALITY, 88])
    cv2.imwrite(str(paths["heatmap_path"]), heatmap, [cv2.IMWRITE_JPEG_QUALITY, 85])
    cv2.imwrite(str(paths["before_path"]), before, [cv2.IMWRITE_JPEG_QUALITY, 88])
    cv2.imwrite(str(paths["aligned_path"]), aligned, [cv2.IMWRITE_JPEG_QUALITY, 88])
    for key, path in paths.items():
        setattr(result, key, str(path))


def crop_pair(before_path: str | Path, aligned_after_path: str | Path, region: DamageRegion, pad: float = 0.6) -> tuple[bytes, bytes]:
    """Prerjet e së njëjtës zonë para/pas, si JPEG, për verifikimin me AI."""
    before = _load(before_path)
    after = _load(aligned_after_path)
    h, w = before.shape[:2]
    px, py = int(region.w * pad) + 20, int(region.h * pad) + 20
    x0, y0 = max(region.x - px, 0), max(region.y - py, 0)
    x1, y1 = min(region.x + region.w + px, w), min(region.y + region.h + py, h)
    encode = lambda img: cv2.imencode(".jpg", img[y0:y1, x0:x1], [cv2.IMWRITE_JPEG_QUALITY, 90])[1].tobytes()
    return encode(before), encode(after)
