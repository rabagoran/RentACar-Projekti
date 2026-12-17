# Trajnimi i modelit për detektimin e dëmtimeve (hibrid me OpenCV)

> **Statusi: JO AKTIV.** Projekti aktualisht përdor vetëm OpenCV (`DAMAGE_MODEL=off`).
> Ky udhëzues është për zgjerimin e mundshëm, nëse vendoset me profesorin.

## Si funksionon detektimi hibrid

| Metoda | Çka di | Çka nuk di |
|--------|--------|------------|
| **OpenCV** (krahasimi para/pas) | **KU** ndryshoi vetura mes marrjes dhe kthimit | **ÇFARË** është ndryshimi (dëm apo pluhur/reflektim); i humbet gropat e buta |
| **Modeli YOLO** (i trajnuar) | **ÇFARË** është dëmi (gërvishtje, gropë, xham i thyer...), edhe në një foto të vetme | Nëse dëmi ishte aty **para** marrjes |

Bashkë (kodi: `app/damage/hybrid.py`):

1. OpenCV gjen zonë **dhe** modeli sheh dëm aty → **BOTH**: besueshmëri më e lartë + lloji i dëmit.
2. OpenCV gjen zonë, modeli jo → mbetet me besueshmëri pak më të ulët (vendos admini).
3. Modeli gjen dëm që OpenCV e humbi (p.sh. gropë) → shtohet si **MODEL**, **vetëm** nëse
   i njëjti dëm **nuk** shihet në foton e marrjes (pra është i ri) dhe modeli është ≥ 55% i sigurt.
4. Admini konfirmon ose refuzon çdo zonë, si më parë.

Pa modelin e trajnuar, sistemi punon si më parë vetëm me OpenCV. Asgjë nuk prishet.

## Të dhënat: CarDD

**CarDD** (Car Damage Detection, Wang et al., IEEE T-ITS 2023) ka rreth 4000 foto me rreth 9000 dëmtime të shënuara në 6 klasa:
`dent` (gropë), `scratch` (gërvishtje), `crack` (çarje), `glass_shatter` (xham i thyer), `lamp_broken` (dritë e thyer), `tire_flat` (gomë e shpuar).

- Faqja: https://cardd-ustc.github.io (shkarkimi bëhet pas plotësimit të formularit, **vetëm për qëllime akademike**)
- Merrni versionin **CarDD_COCO** dhe vendoseni në Google Drive.

> Alternativë pa formular: dataset-et publike "car damage" në Roboflow Universe (eksportim direkt në formatin "YOLOv8").
> Në atë rast anashkaloni hapin `prepare` dhe vendosni `data.yaml` e Roboflow-it te `training/datasets/cardd-yolo/`.

## Trajnimi në Google Colab (GPU falas, ~1–2 orë)

1. https://colab.research.google.com → *New notebook* → **Runtime → Change runtime type → T4 GPU**.
2. Ngarkoni `train_damage_model.py` në Colab (ikona e dosjes majtas → Upload).
3. Ekzekutoni qelizat:

```python
!pip install ultralytics
from google.colab import drive
drive.mount('/content/drive')

!python train_damage_model.py prepare --coco /content/drive/MyDrive/CarDD_COCO
!python train_damage_model.py train --epochs 80 --base yolov8s.pt
```

4. Në fund shfaqet saktësia (mAP50) për çdo klasë. Grafikët dhe shembujt janë te `runs/cardd/`
   (`results.png`, `confusion_matrix.png`, `val_batch0_pred.jpg`). Ruajini për dokumentim/prezantim.
5. Shkarkoni `runs/cardd/weights/best.pt` dhe vendoseni te **`backend/models/damage-yolo.pt`**.

## Aktivizimi në projekt

```powershell
cd backend
.venv\Scripts\python.exe -m pip install -r requirements-model.txt   # ultralytics + torch (~1 GB, një herë)
```

Në `backend/.env`:

```
DAMAGE_MODEL=on
DAMAGE_MODEL_PATH=models/damage-yolo.pt
DAMAGE_MODEL_CONF=0.35
```

Rinisni serverin. Kontrolloni http://localhost:8000/api/health: `"damage_model": {"enabled": true, ...}`.
Në raportin e inspektimit secili dëm tregon **"found by: photo comparison / trained model / both"**.

## Matja: OpenCV vetëm vs. hibrid

```powershell
.venv\Scripts\python.exe test_detektimi.py --cars 10            # vetëm OpenCV   -> test_results/rezultatet.csv
.venv\Scripts\python.exe test_detektimi.py --cars 10 --model    # hibrid          -> test_results/rezultatet_hibrid.csv
```

Krahasoni sa dëmtime u gjetën dhe sa alarme të rreme pati në të dyja tabelat.
**Kujdes:** dëmtimet në këtë test janë vizatuar me kod, jo dëmtime të vërteta. Modeli i trajnuar në foto reale
mund t'i njohë më pak se dëmtimet e vërteta. Testi përfundimtar bëhet me foto të vërteta.

## Çfarë të pritet (realisht)

- Në CarDD, modelet YOLO arrijnë zakonisht **mAP50 rreth 0.6–0.75**. Gërvishtjet e holla janë klasa më e vështirë;
  xhami i thyer dhe goma e shpuar janë më të lehtat.
- Modeli **nuk** e zëvendëson krahasimin para/pas, por e plotëson. Vendimi final për para mbetet te njeriu.
