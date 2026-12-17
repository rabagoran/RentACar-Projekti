"""
Trajnimi i modelit YOLO për detektimin e dëmtimeve të veturave.

Punon njësoj në Google Colab (GPU falas – e rekomanduar) dhe në kompjuter (shumë më ngadalë).
Udhëzuesi i plotë hap pas hapi: training/README.md

    # 1. CarDD vjen në formatin COCO -> konvertohet në formatin YOLO
    python train_damage_model.py prepare --coco /path/CarDD_COCO

    # 2. trajnimi (në Colab me GPU: ~1–2 orë për 80 epoka)
    python train_damage_model.py train --epochs 80

    # 3. modeli më i mirë kopjohet te backend/models/damage-yolo.pt
    python train_damage_model.py export
"""
import argparse
import shutil
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATASETS = HERE / "datasets"
YOLO_DIR = DATASETS / "cardd-yolo"
RUNS = HERE / "runs"
TARGET = HERE.parent / "models" / "damage-yolo.pt"

# Klasat e CarDD (renditja e kategorive në skedarët COCO)
CLASSES = ["dent", "scratch", "crack", "glass_shatter", "lamp_broken", "tire_flat"]


def prepare(coco_dir: Path) -> None:
    """CarDD_COCO/{annotations,train2017,val2017,test2017} -> YOLO (images/ + labels/ + data.yaml)."""
    from ultralytics.data.converter import convert_coco

    annotations = coco_dir / "annotations"
    if not annotations.exists():
        raise SystemExit(f"Nuk u gjet {annotations}. Shkarkoni CarDD (formati COCO) dhe jepni dosjen kryesore.")
    out = DATASETS / "_converted"
    shutil.rmtree(out, ignore_errors=True)
    convert_coco(labels_dir=str(annotations), save_dir=str(out), use_segments=False, cls91to80=False)

    shutil.rmtree(YOLO_DIR, ignore_errors=True)
    for split in ("train", "val", "test"):
        images = coco_dir / f"{split}2017"
        labels = next(out.glob(f"labels/*{split}*"), None)
        if not images.exists() or labels is None:
            print(f"  (ndarja '{split}' mungon – anashkalohet)")
            continue
        shutil.copytree(images, YOLO_DIR / "images" / split)
        shutil.copytree(labels, YOLO_DIR / "labels" / split)
        print(f"  {split}: {len(list(images.glob('*.jpg')))} foto")

    test_line = "test: images/test\n" if (YOLO_DIR / "images" / "test").exists() else ""
    (YOLO_DIR / "data.yaml").write_text(
        f"path: {YOLO_DIR.as_posix()}\ntrain: images/train\nval: images/val\n{test_line}"
        f"names:\n" + "".join(f"  {i}: {name}\n" for i, name in enumerate(CLASSES)),
        encoding="utf-8")
    shutil.rmtree(out, ignore_errors=True)
    print(f"Gati: {YOLO_DIR / 'data.yaml'}")


def train(epochs: int, base: str, imgsz: int, batch: int) -> None:
    from ultralytics import YOLO

    data = YOLO_DIR / "data.yaml"
    if not data.exists():
        raise SystemExit("Së pari: python train_damage_model.py prepare --coco <dosja e CarDD>")
    model = YOLO(base)   # p.sh. yolov8s.pt – modeli bazë i para-trajnuar (shkarkohet automatikisht)
    model.train(data=str(data), epochs=epochs, imgsz=imgsz, batch=batch, project=str(RUNS), name="cardd",
                exist_ok=True, patience=20, plots=True)
    metrics = model.val(data=str(data), split="test" if "test:" in data.read_text() else "val")
    print(f"\nmAP50: {metrics.box.map50:.3f}   mAP50-95: {metrics.box.map:.3f}")
    for i, name in enumerate(CLASSES):
        print(f"  {name:14} AP50 = {metrics.box.ap50[i]:.3f}")


def export() -> None:
    best = RUNS / "cardd" / "weights" / "best.pt"
    if not best.exists():
        raise SystemExit(f"Nuk u gjet {best}. Trajnoni modelin së pari (ose kopjojeni best.pt nga Colab).")
    TARGET.parent.mkdir(exist_ok=True)
    shutil.copy(best, TARGET)
    print(f"Modeli u kopjua te {TARGET}. Vendosni DAMAGE_MODEL=on në backend/.env dhe rinisni serverin.")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("prepare", help="konverto CarDD (COCO) në formatin YOLO")
    p.add_argument("--coco", type=Path, required=True)
    t = sub.add_parser("train", help="trajno modelin")
    t.add_argument("--epochs", type=int, default=80)
    t.add_argument("--base", default="yolov8s.pt", help="yolov8n.pt (i shpejtë) | yolov8s.pt | yolov8m.pt (më i saktë)")
    t.add_argument("--imgsz", type=int, default=640)
    t.add_argument("--batch", type=int, default=16)
    sub.add_parser("export", help="kopjo modelin më të mirë te backend/models/")
    args = parser.parse_args()

    if args.command == "prepare":
        prepare(args.coco)
    elif args.command == "train":
        train(args.epochs, args.base, args.imgsz, args.batch)
    else:
        export()


if __name__ == "__main__":
    main()
