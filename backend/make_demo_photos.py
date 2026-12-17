"""
Krijon të gjitha fotot demo të projektit, me dëmtime që duken si në realitet.

  1. backend/demo/para|pas/          – Fiat 500: fotot e rezervimeve demo që krijon seed.py
  2. foto-prezantimi/                – për demonstrimin live në klasë:
       Mazda CX-5  – kthehet me 3 dëmtime (gërvishtje përgjatë derës, gropë me bojë të krisur
                     te parafango, fërkim në qoshen e parakolpit)
       Mercedes A  – kthehet PA dëm, por me dritë, hije dhe kënd tjetër
  3. frontend/images/inspection-demo.jpg – fotoja e faqes kryesore (BMW); kutitë i vizaton
                                           detektori i vërtetë (detector.analyze), jo me dorë

Fotot "para" janë foto reale të veturave (Wikimedia Commons). Te fotot "pas" dëmtimet vizatohen
mbi trupin e veturës duke ndjekur dritën e fotos (gërvishtjet kanë vija të holla në drejtimin e
fërkimit, boja e rënë e zbulon abetaren ose plastikën, gropa e shtrembëron reflektimin), pastaj
ndryshohet këndi, drita dhe cilësia si te fotoja me telefon.

    .venv\\Scripts\\python.exe make_demo_photos.py
"""
import tempfile
from pathlib import Path

import cv2
import numpy as np

from test_detektimi import camera_shift, crop, lighting, phone_quality, soft_shadow

BACKEND = Path(__file__).resolve().parent
ROOT = BACKEND.parent
CARS = ROOT / "frontend" / "images" / "cars"
SS = 4  # vizatimi bëhet 4× më i madh dhe zvogëlohet, që skajet të jenë të buta si në foto


# ---------- ndihmëse ----------

def _noise(rng, h, w, sigma):
    """Zhurmë e butë (njolla), e normalizuar: mesatarja 0, devijimi 1."""
    f = cv2.GaussianBlur(rng.normal(0, 1, (h, w)).astype(np.float32), (0, 0), sigma)
    return (f - f.mean()) / (f.std() + 1e-6)


def _streak_noise(rng, h, w, angle_deg, length, sigma=0.7):
    """Zhurmë e zgjatur në një drejtim: vija të holla si ato që lë fërkimi."""
    k = length | 1
    kernel = np.zeros((k, k), np.float32)
    cv2.line(kernel, (0, k // 2), (k - 1, k // 2), 1.0, 1)
    rot = cv2.getRotationMatrix2D(((k - 1) / 2, (k - 1) / 2), -angle_deg, 1)
    kernel = cv2.warpAffine(kernel, rot, (k, k))
    kernel /= kernel.sum()
    f = cv2.filter2D(rng.normal(0, 1, (h, w)).astype(np.float32), -1, kernel)
    f = cv2.GaussianBlur(f, (0, 0), sigma)
    return (f - f.mean()) / (f.std() + 1e-6)


def _blend(img, alpha, color):
    a = np.clip(alpha, 0, 1)[..., None]
    return img * (1 - a) + np.asarray(color, np.float32) * a


def _local_light(img, sigma):
    """Ndriçimi i zonës përreth – ngjyrat e dëmtimit përshtaten me dritën e fotos."""
    gray = cv2.cvtColor(np.clip(img, 0, 255).astype(np.uint8), cv2.COLOR_BGR2GRAY).astype(np.float32)
    return cv2.GaussianBlur(gray, (0, 0), sigma)[..., None]


def _rotated_coords(h, w, center, angle_deg):
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    th = np.deg2rad(angle_deg)
    u = np.float32([np.cos(th), np.sin(th)])
    v = np.float32([-u[1], u[0]])
    cx, cy = np.float32(center[0]), np.float32(center[1])
    along = (xx - cx) * u[0] + (yy - cy) * u[1]
    across = (xx - cx) * v[0] + (yy - cy) * v[1]
    return xx, yy, along, across, u, v


# ---------- dëmtimet ----------

def scrape(img, center, size, angle_deg, rng, under=(74, 75, 78), bare=1.0, lines=70):
    """
    Gërvishtje / fërkim (me mur, shtyllë parkingu, veturë tjetër):
      * llaku bëhet mat dhe më i çelët,
      * dhjetëra vija të holla në drejtimin e lëvizjes (të bardha dhe të errëta),
      * në mes boja bie dhe duket shtresa poshtë: abetarja gri te dera, plastika te parakolpi,
      * skaji i bojës së thyer është i bardhë.
    size = (gjysma e gjatësisë, gjysma e gjerësisë) në piksel.
    """
    img = img.astype(np.float32)
    h, w = img.shape[:2]
    a, b = size
    _, _, along, across, u, v = _rotated_coords(h, w, center, angle_deg)
    taper = np.clip(1.0 - 0.5 * (along / a + 1) / 2, 0.35, 1)        # më e gjerë ku nisi goditja
    r = np.sqrt((along / a) ** 2 + (across / (b * taper)) ** 2)
    edge = _noise(rng, h, w, 2.5) * 0.18
    region = np.clip((1.0 - r + edge) * 4, 0, 1)

    light = _local_light(img, 8)
    out = _blend(img, region * 0.45, np.clip(light * 0.55 + 105, 0, 235))      # llaku mat

    bright = np.zeros((h * SS, w * SS), np.float32)
    dark = np.zeros((h * SS, w * SS), np.float32)
    c = np.float32(center)
    for _ in range(lines):
        p = c + u * rng.uniform(-1.0, 0.8) * a + v * rng.normal(0, 0.45) * b
        q = p + u * rng.uniform(0.15, 0.7) * a + v * rng.normal(0, 0.6)
        target, value = (dark, rng.uniform(0.3, 0.8)) if rng.random() < 0.3 else (bright, rng.uniform(0.25, 0.9))
        cv2.line(target, tuple((p * SS).astype(int)), tuple((q * SS).astype(int)), float(value),
                 int(rng.uniform(0.6, 1.5) * SS), cv2.LINE_AA)
    zone = cv2.GaussianBlur(np.clip((1.15 - r + edge) * 3, 0, 1), (0, 0), 1.5)
    bright = cv2.resize(bright, (w, h), interpolation=cv2.INTER_AREA) * zone
    dark = cv2.resize(dark, (w, h), interpolation=cv2.INTER_AREA) * zone
    out = _blend(out, bright * 0.8, np.clip(light * 0.3 + 185, 0, 245))
    out = _blend(out, dark * 0.75, (70, 72, 75))

    # boja e rënë: copa të zgjatura në drejtim të goditjes
    patch_r = np.sqrt(((along + 0.3 * a) / (a * 0.5 * bare)) ** 2 + (across / (b * 0.45)) ** 2)
    streaks = _streak_noise(rng, h, w, angle_deg, 31)
    exposed = np.clip(((1.0 - patch_r) * 1.6 + _noise(rng, h, w, 3) * 0.3 + streaks * 0.55 - 0.55) * 3.5, 0, 1)
    texture = _streak_noise(rng, h, w, angle_deg, 9, 0.5)
    rim = np.clip(cv2.GaussianBlur(exposed, (0, 0), 1.0) - exposed, 0, 1) * 1.8
    out = _blend(out, rim * region, (222, 223, 224))
    out = _blend(out, exposed * 0.9, np.float32(under) + 16 * texture[..., None])
    return np.clip(out, 0, 255).astype(np.uint8)


def dent(img, center, size, angle_deg, rng, depth=1.0):
    """
    Gropë nga goditja: sipërfaqja e shtypur e shtrembëron reflektimin (pikselët zhvendosen),
    ana që shikon poshtë errësohet dhe ajo që shikon qiellin ndriçohet. Në pikën e goditjes
    boja krisët dhe bie në copa të vogla (duket abetarja gri).
    """
    img = img.astype(np.float32)
    h, w = img.shape[:2]
    a, b = size
    xx, yy, along, across, _, _ = _rotated_coords(h, w, center, angle_deg)
    bowl = np.exp(-((along / a) ** 2 + (across / b) ** 2) * 1.6)
    crease = np.exp(-(across / (b * 0.16)) ** 2) * np.exp(-(along / (a * 0.75)) ** 2)
    height = (-depth * (bowl * 7.0 + crease * 3.0)).astype(np.float32)

    gx = cv2.Sobel(height, cv2.CV_32F, 1, 0, ksize=3) / 8
    gy = cv2.Sobel(height, cv2.CV_32F, 0, 1, ksize=3) / 8
    out = cv2.remap(img, xx + gx * 6.0, yy + gy * 6.0, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
    # drita vjen nga lart-majtas; normalja e sipërfaqes është (-gx, -gy, 1)
    shade = cv2.GaussianBlur(-(gx * -0.55 + gy * -0.75), (0, 0), 1.0)
    out = out * (1.0 + np.clip(shade * 0.55, -0.45, 0.6))[..., None]
    out = out + (255 - out) * np.clip((shade - 0.25) * 0.5, 0, 0.6)[..., None]

    big = np.zeros((h * SS, w * SS), np.uint8)
    for k in range(4):   # një copë kryesore dhe disa të vogla përreth
        c = np.float32(center) + (0 if k == 0 else rng.normal(0, b * 0.35, 2))
        ang = np.linspace(0, 2 * np.pi, 14, endpoint=False)
        rad = b * (0.2 if k == 0 else rng.uniform(0.05, 0.09)) * rng.uniform(0.55, 1.0, 14)
        pts = np.stack([c[0] + rad * np.cos(ang) * 1.25, c[1] + rad * np.sin(ang)], 1)
        cv2.fillPoly(big, [(pts * SS).astype(np.int32)], 255, cv2.LINE_AA)
    chip = cv2.resize(big, (w, h), interpolation=cv2.INTER_AREA).astype(np.float32) / 255
    rim = np.clip(cv2.GaussianBlur(chip, (0, 0), 0.9) - chip, 0, 1) * 1.8
    out = _blend(out, rim, (236, 236, 234))
    out = _blend(out, chip * 0.9, (150, 152, 154))
    return np.clip(out, 0, 255).astype(np.uint8)


# ---------- fotot ----------

def phone_after(img, rng, shift=0.02, shadow=True):
    """Fotoja e kthimit: kënd paksa tjetër, dritë tjetër, hije dhe cilësi si te telefoni."""
    out = lighting(camera_shift(img, rng, shift), rng)
    if shadow:
        out = soft_shadow(out, rng)
    return phone_quality(out, rng)


def save(path: Path, img, quality=92):
    path.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(path), img, [cv2.IMWRITE_JPEG_QUALITY, quality])


def make_fiat_demo(seed=7):
    """backend/demo – Fiat 500. FRONT: 3 dëmtime; RIGHT: pa dëm (vetëm kënd e dritë tjetër)."""
    rng = np.random.default_rng(seed)
    fiat = cv2.imread(str(CARS / "fiat-500.jpg"))
    damaged = scrape(fiat, (650, 352), (82, 6), 4, rng, under=(120, 124, 128), bare=1.3)   # dera
    damaged = dent(damaged, (398, 348), (38, 22), -10, rng)                                # parafango
    damaged = scrape(damaged, (276, 470), (34, 12), -12, rng)                              # parakolpi
    mirror = cv2.flip(fiat, 1)          # "ana e djathtë" – e njëjta foto e pasqyruar
    save(BACKEND / "demo" / "para" / "FRONT.jpg", crop(fiat)[0])
    save(BACKEND / "demo" / "para" / "RIGHT.jpg", crop(mirror)[0])
    save(BACKEND / "demo" / "pas" / "FRONT.jpg", crop(phone_after(damaged, rng, 0.015, shadow=False))[0], 90)
    save(BACKEND / "demo" / "pas" / "RIGHT.jpg", crop(phone_after(mirror, rng, 0.015, shadow=False))[0], 90)


def make_presentation(seed=23):
    """foto-prezantimi – Mazda CX-5 me 3 dëmtime dhe Mercedes A pa dëm."""
    rng = np.random.default_rng(seed)
    mazda = cv2.imread(str(CARS / "mazda-cx-5.jpg"))
    damaged = scrape(mazda, (288, 342), (72, 6), 7, rng, under=(100, 102, 105), bare=1.3)  # dera e përparme
    damaged = dent(damaged, (456, 302), (40, 24), -12, rng)                                # parafango
    damaged = scrape(damaged, (580, 476), (40, 15), -18, rng)                              # qoshja e parakolpit
    folder = ROOT / "foto-prezantimi" / "1-Mazda-CX-5-me-demtime"
    save(folder / "1-PARA-marrja-FRONT.jpg", crop(mazda)[0])
    save(folder / "2-PAS-kthimi-FRONT.jpg", crop(phone_after(damaged, rng))[0])

    merc = cv2.imread(str(CARS / "mercedes-benz-a-class.jpg"))
    folder = ROOT / "foto-prezantimi" / "2-Mercedes-A-pa-dem"
    save(folder / "1-PARA-marrja-FRONT.jpg", crop(merc)[0])
    save(folder / "2-PAS-kthimi-FRONT.jpg", crop(phone_after(merc, rng))[0])


def make_website_photo(seed=4):
    """frontend/images/inspection-demo.jpg – majtas marrja, djathtas kthimi me kutitë e detektorit."""
    from app.damage import detector

    rng = np.random.default_rng(seed)
    bmw = cv2.imread(str(CARS / "bmw-3-series.jpg"))
    damaged = scrape(bmw, (672, 292), (66, 5), -2, rng, under=(96, 98, 100), bare=1.3)   # dera e përparme
    damaged = dent(damaged, (782, 262), (28, 17), -8, rng)                                # dera e pasme
    damaged = scrape(damaged, (408, 396), (28, 10), -22, rng)                             # parakolpi
    before = crop(bmw)[0]
    after = crop(phone_quality(lighting(camera_shift(damaged, rng, 0.012), rng), rng))[0]

    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        save(tmp / "before.jpg", before, 95)
        save(tmp / "after.jpg", after, 95)
        result = detector.analyze(tmp / "before.jpg", tmp / "after.jpg", tmp / "analysis")
        left, right = cv2.imread(result.before_path), cv2.imread(result.annotated_path)

    height = 420
    fit = lambda img: cv2.resize(img, (int(img.shape[1] * height / img.shape[0]), height), interpolation=cv2.INTER_AREA)
    gap = np.full((height, 8, 3), 255, np.uint8)
    save(ROOT / "frontend" / "images" / "inspection-demo.jpg", np.hstack([fit(left), gap, fit(right)]), 88)
    return result


def main():
    make_fiat_demo()
    make_presentation()
    result = make_website_photo()
    print("Fotot demo u krijuan: backend/demo, foto-prezantimi, frontend/images/inspection-demo.jpg")
    print(f"  faqja kryesore: {len(result.regions)} dëmtime të gjetura nga detektori")


if __name__ == "__main__":
    main()
