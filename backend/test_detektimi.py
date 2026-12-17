"""
Testimi i algoritmit të detektimit të dëmtimeve mbi FOTO REALE të veturave.

Burimi: 28 fotot reale në frontend/images/cars/ (Wikimedia Commons).
Për çdo veturë krijohen çifte foto "para" / "pas" që imitojnë kushtet reale të fotografimit
me telefon, dhe kontrollohet nëse algoritmi:

  * NUK gjen dëm kur vetura nuk është dëmtuar (alarmet e rreme), edhe kur ndryshon
    këndi, drita, hija, zhurma e kamerës, kompresimi JPEG;
  * GJEN dëmin kur në foton "pas" shtohet gërvishtje, gropë, bojë e hequr ose ngjitëse.

    .venv\\Scripts\\python.exe test_detektimi.py            # të gjitha veturat
    .venv\\Scripts\\python.exe test_detektimi.py --cars 5   # vetëm 5 të parat (më shpejt)

Rezultati: tabela në terminal + test_results/rezultatet.csv + foto shembull në test_results/.
Kujdes: dëmtimet këtu vizatohen me kod mbi foto reale. Testi përfundimtar mbetet
fotografimi i një veture të vërtetë dy herë me telefon (shih Dokumentimi.docx, kapitulli 7).
"""
import argparse
import csv
import sys
import time
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
from app.damage.detector import WORK_WIDTH, analyze  # noqa: E402

ROOT = Path(__file__).resolve().parent
CARS_DIR = ROOT.parent / "frontend" / "images" / "cars"
OUT_DIR = ROOT / "test_results"
TMP_DIR = OUT_DIR / "_tmp"
CROP = 0.06  # sa pritet nga skajet, që zhvendosja e kamerës të mos lërë skaje të zeza


# ---------- kushtet e fotografimit (pa dëm) ----------

def camera_shift(img, rng, strength, return_h=False):
    """Kënd paksa tjetër: secili qosh i fotos zhvendoset deri në `strength` të gjerësisë."""
    h, w = img.shape[:2]
    src = np.float32([[0, 0], [w, 0], [w, h], [0, h]])
    dst = src + rng.uniform(-strength, strength, (4, 2)).astype(np.float32) * np.float32([w, h])
    H = cv2.getPerspectiveTransform(src, dst)
    out = cv2.warpPerspective(img, H, (w, h), borderMode=cv2.BORDER_REPLICATE)
    return (out, H) if return_h else out


def lighting(img, rng):
    """Dritë tjetër: gama, ngjyra e dritës (ngrohtë/ftohtë) dhe ndriçim i përgjithshëm."""
    out = img.astype(np.float32) / 255
    out = out ** rng.uniform(0.75, 1.3)
    out *= np.float32([rng.uniform(0.9, 1.1), 1.0, rng.uniform(0.9, 1.1)])  # BGR
    out *= rng.uniform(0.85, 1.15)
    return np.clip(out * 255, 0, 255).astype(np.uint8)


def soft_shadow(img, rng):
    """Hije e butë mbi një pjesë të fotos (re, ndërtesë, pemë)."""
    h, w = img.shape[:2]
    xx = np.linspace(0, 1, w)[None, :]
    yy = np.linspace(0, 1, h)[:, None]
    angle = rng.uniform(0, np.pi)
    ramp = np.cos(angle) * xx + np.sin(angle) * yy
    ramp = (ramp - ramp.min()) / (ramp.max() - ramp.min())
    shade = 1 - 0.35 * np.clip((ramp - rng.uniform(0.3, 0.6)) * 4, 0, 1)
    return np.clip(img * shade[..., None], 0, 255).astype(np.uint8)


def phone_quality(img, rng):
    """Zhurma e sensorit, mjegullim i lehtë dhe kompresim JPEG si te telefoni."""
    out = img.astype(np.float32) + rng.normal(0, rng.uniform(3, 7), img.shape)
    out = np.clip(out, 0, 255).astype(np.uint8)
    if rng.random() < 0.5:
        out = cv2.GaussianBlur(out, (3, 3), 0)
    q = int(rng.integers(55, 80))
    return cv2.imdecode(cv2.imencode(".jpg", out, [cv2.IMWRITE_JPEG_QUALITY, q])[1], cv2.IMREAD_COLOR)


NO_DAMAGE_SCENARIOS = {
    "N1 kend i ndryshem":       lambda im, r: camera_shift(im, r, 0.03),
    "N2 drite + hije":          lambda im, r: soft_shadow(lighting(im, r), r),
    "N3 zhurme + JPEG":         lambda im, r: phone_quality(im, r),
    "N4 te gjitha bashke":      lambda im, r: phone_quality(soft_shadow(lighting(camera_shift(im, r, 0.03), r), r), r),
    "N5 kend i madh (6%)":      lambda im, r: phone_quality(lighting(camera_shift(im, r, 0.06), r), r),
}


# ---------- dëmtimet (vizatohen mbi trupin e veturës) ----------

def _body_point(img, rng):
    """Zgjedh një pikë në trupin e veturës: pjesa e mesme e fotos, larg rrotave dhe qiellit."""
    h, w = img.shape[:2]
    return int(rng.uniform(0.3, 0.7) * w), int(rng.uniform(0.45, 0.62) * h)


def add_scratch(img, rng):
    h, w = img.shape[:2]
    x, y = _body_point(img, rng)
    length = rng.uniform(0.10, 0.18) * w
    ang = rng.uniform(-0.25, 0.25)
    n = 20
    t = np.linspace(0, 1, n)[:, None]
    pts = np.array([x, y]) + t * np.array([np.cos(ang), np.sin(ang)]) * length + rng.normal(0, 1.5, (n, 2))
    pts = pts.astype(np.int32).reshape(-1, 1, 2)
    cv2.polylines(img, [pts], False, (215, 218, 222), max(2, w // 400), cv2.LINE_AA)
    x0, y0, bw, bh = cv2.boundingRect(pts)
    return [x0, y0, bw, bh]


def add_dent(img, rng):
    """Gropë: zonë me hije në njërën anë dhe shkëlqim në tjetrën (siç e kthen drita)."""
    h, w = img.shape[:2]
    x, y = _body_point(img, rng)
    r = int(rng.uniform(0.03, 0.05) * w)
    yy, xx = np.mgrid[-r:r, -r:r]
    d = np.sqrt(xx ** 2 + yy ** 2) / r
    inside = d < 1
    shade = np.where(inside, -60 * (xx / r) * (1 - d), 0).astype(np.float32)
    y0, y1, x0, x1 = y - r, y + r, x - r, x + r
    patch = img[y0:y1, x0:x1].astype(np.float32) + shade[..., None]
    img[y0:y1, x0:x1] = np.clip(patch, 0, 255).astype(np.uint8)
    return [x0, y0, 2 * r, 2 * r]


def add_paint_chip(img, rng):
    """Bojë e hequr: njollë e parregullt me ngjyrë abetareje (gri/e bardhë)."""
    h, w = img.shape[:2]
    x, y = _body_point(img, rng)
    r = rng.uniform(0.012, 0.025) * w
    ang = np.linspace(0, 2 * np.pi, 14, endpoint=False)
    rad = r * rng.uniform(0.6, 1.2, 14)
    pts = np.stack([x + rad * np.cos(ang), y + rad * np.sin(ang)], 1).astype(np.int32)
    cv2.fillPoly(img, [pts], (178, 180, 182), cv2.LINE_AA)
    return list(cv2.boundingRect(pts))


def add_sticker(img, rng):
    """Ngjitëse / letër mbi veturë – testi që mund të bëhet edhe me telefon."""
    h, w = img.shape[:2]
    x, y = _body_point(img, rng)
    bw, bh = int(rng.uniform(0.04, 0.07) * w), int(rng.uniform(0.03, 0.05) * w)
    color = (40, 40, 200) if rng.random() < 0.5 else (235, 235, 235)
    cv2.rectangle(img, (x, y), (x + bw, y + bh), color, -1)
    return [x, y, bw, bh]


DAMAGE_SCENARIOS = {
    "D1 gervishtje":   add_scratch,
    "D2 grope":        add_dent,
    "D3 boje e hequr": add_paint_chip,
    "D4 ngjitese":     add_sticker,
}


# ---------- ekzekutimi ----------

def crop(img):
    h, w = img.shape[:2]
    cy, cx = int(h * CROP), int(w * CROP)
    return img[cy:h - cy, cx:w - cx], (cx, cy)


def overlaps(region, box, margin=10):
    """Zona e gjetur e mbulon dëmin – dhe nuk është një kuti gjigante që mbulon gjysmën e fotos."""
    x, y, w, h = box
    touches = (region.x - margin < x + w and x - margin < region.x + region.w
               and region.y - margin < y + h and y - margin < region.y + region.h)
    return touches and region.w * region.h <= 12 * max(w * h, 400)


MODEL = None   # vendoset me --model: funksioni i modelit të trajnuar (detektimi hibrid)


def run_pair(before, after, tag):
    TMP_DIR.mkdir(parents=True, exist_ok=True)
    bp, ap = TMP_DIR / f"{tag}_before.jpg", TMP_DIR / f"{tag}_after.jpg"
    cv2.imwrite(str(bp), before, [cv2.IMWRITE_JPEG_QUALITY, 95])
    cv2.imwrite(str(ap), after, [cv2.IMWRITE_JPEG_QUALITY, 95])
    return analyze(bp, ap, TMP_DIR / tag, model=MODEL)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--cars", type=int, default=0, help="sa vetura të testohen (0 = të gjitha)")
    parser.add_argument("--model", action="store_true",
                        help="detektimi hibrid me modelin e trajnuar (models/damage-yolo.pt)")
    args = parser.parse_args()

    global MODEL
    csv_name = "rezultatet.csv"
    if args.model:
        from app.damage import model_detector
        if not model_detector.status().get("enabled"):
            raise SystemExit("Modeli nuk u gjet. Trajnojeni sipas training/README.md dhe vendoseni te models/damage-yolo.pt")
        MODEL = model_detector.detect
        csv_name = "rezultatet_hibrid.csv"

    cars = sorted(CARS_DIR.glob("*.jpg"))
    if args.cars:
        cars = cars[:args.cars]
    OUT_DIR.mkdir(exist_ok=True)
    rows = []
    started = time.time()

    for ci, car_path in enumerate(cars):
        original = cv2.imread(str(car_path))
        name = car_path.stem
        before, (ox, oy) = crop(original)
        scale = WORK_WIDTH / before.shape[1]

        for si, (scen, fn) in enumerate(NO_DAMAGE_SCENARIOS.items()):
            rng = np.random.default_rng(1000 * ci + si)
            after, _ = crop(fn(original.copy(), rng))
            res = run_pair(before, after, f"{name}_N{si}")
            rows.append({"vetura": name, "skenari": scen, "lloji": "pa dem",
                         "u_gjet_demi": "", "alarme_te_rreme": len(res.regions),
                         "drejtimi": res.alignment_quality})

        for si, (scen, fn) in enumerate(DAMAGE_SCENARIOS.items()):
            rng = np.random.default_rng(5000 + 1000 * ci + si)
            damaged = original.copy()
            bx, by, bw, bh = fn(damaged, rng)
            # pas dëmit: kënd paksa tjetër, dritë tjetër dhe cilësi telefoni
            shifted, H = camera_shift(damaged, rng, 0.02, return_h=True)
            after, _ = crop(phone_quality(soft_shadow(lighting(shifted, rng), rng), rng))
            # kutia e dëmit në koordinatat e fotos "para" (algoritmi e drejton "pas" sipas "para")
            box = [int((bx - ox) * scale), int((by - oy) * scale), int(bw * scale), int(bh * scale)]
            res = run_pair(before, after, f"{name}_D{si}")
            hit = [r for r in res.regions if overlaps(r, box)]
            rows.append({"vetura": name, "skenari": scen, "lloji": "me dem",
                         "u_gjet_demi": "PO" if hit else "JO",
                         "alarme_te_rreme": len(res.regions) - len(hit),
                         "drejtimi": res.alignment_quality})
        print(f"[{ci + 1}/{len(cars)}] {name}", flush=True)

    with open(OUT_DIR / csv_name, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)

    print(f"\nKohezgjatja: {time.time() - started:.0f} s, {len(rows)} krahasime\n")
    print(f"{'Skenari':26} {'Rezultati':>34}")
    for scen in list(NO_DAMAGE_SCENARIOS) + list(DAMAGE_SCENARIOS):
        sel = [r for r in rows if r["skenari"] == scen]
        if sel[0]["lloji"] == "pa dem":
            clean = sum(r["alarme_te_rreme"] == 0 for r in sel)
            print(f"{scen:26} {clean:>3}/{len(sel)} pa asnje alarm te rreme")
        else:
            found = sum(r["u_gjet_demi"] == "PO" for r in sel)
            fp = sum(r["alarme_te_rreme"] for r in sel)
            print(f"{scen:26} {found:>3}/{len(sel)} u gjet, {fp} alarme te rreme")


if __name__ == "__main__":
    main()
