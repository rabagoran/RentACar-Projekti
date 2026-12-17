"""Konfigurimi i aplikacionit. Vlerat lexohen nga skedari .env (nëse ekziston) ose nga variablat e mjedisit."""
import os
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
PROJECT_DIR = BACKEND_DIR.parent
FRONTEND_DIR = PROJECT_DIR / "frontend"
DB_DIR = PROJECT_DIR / "database"
# testet e vendosin në një dosje të përkohshme, që të mos prekin fotot e vërteta
UPLOAD_DIR = Path(os.getenv("UPLOAD_DIR") or BACKEND_DIR / "uploads")
DEMO_DIR = BACKEND_DIR / "demo"


def _load_env_file() -> None:
    env_file = BACKEND_DIR / ".env"
    if not env_file.exists():
        return
    for line in env_file.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip())


_load_env_file()

DB_SERVER = os.getenv("DB_SERVER", "localhost")
DB_NAME = os.getenv("DB_NAME", "RentACar")
DB_DRIVER = os.getenv("DB_DRIVER", "ODBC Driver 18 for SQL Server")
# Nëse DB_USER është bosh përdoret Windows Authentication (Trusted_Connection).
DB_USER = os.getenv("DB_USER", "")
DB_PASSWORD = os.getenv("DB_PASSWORD", "")

DEFAULT_JWT_SECRET = "ndrysho-kete-celes-ne-prodhim"
JWT_SECRET = os.getenv("JWT_SECRET", DEFAULT_JWT_SECRET)
if JWT_SECRET in (DEFAULT_JWT_SECRET, "ndrysho-kete-celes") or len(JWT_SECRET) < 32:
    import warnings
    warnings.warn("JWT_SECRET is the default or too short – set a long random value in backend/.env "
                  "(python -c \"import secrets; print(secrets.token_urlsafe(64))\").", stacklevel=1)
JWT_HOURS = int(os.getenv("JWT_HOURS", "12"))

# Verifikimi me AI i dëmtimeve të gjetura nga OpenCV (opsional).
AI_VERIFICATION = os.getenv("AI_VERIFICATION", "off").lower() in ("on", "1", "true", "yes")
AI_MODEL = os.getenv("AI_MODEL", "claude-opus-5-5")

# Modeli i trajnuar (YOLO) për detektimin hibrid – shih backend/training/README.md.
# Tani: off – sistemi përdor vetëm OpenCV. (auto = përdoret nëse skedari i modelit ekziston)
DAMAGE_MODEL = os.getenv("DAMAGE_MODEL", "off").lower()
DAMAGE_MODEL_PATH = os.getenv("DAMAGE_MODEL_PATH", "models/damage-yolo.pt")
DAMAGE_MODEL_CONF = float(os.getenv("DAMAGE_MODEL_CONF", "0.35"))

# Adresa e faqes – përdoret në linkun e rivendosjes së fjalëkalimit.
APP_URL = os.getenv("APP_URL", "http://localhost:8000").rstrip("/")
RESET_TOKEN_MINUTES = int(os.getenv("RESET_TOKEN_MINUTES", "30"))

# Dërgimi i email-ave (opsional). Pa SMTP_HOST, linku i rivendosjes shkruhet në terminalin e serverit.
SMTP_HOST = os.getenv("SMTP_HOST", "")
SMTP_PORT = int(os.getenv("SMTP_PORT", "587"))
SMTP_USER = os.getenv("SMTP_USER", "")
SMTP_PASSWORD = os.getenv("SMTP_PASSWORD", "")
SMTP_FROM = os.getenv("SMTP_FROM", SMTP_USER or "no-reply@rentacar.local")
# Vetëm për prezantim lokal: linku i rivendosjes shfaqet edhe në faqe kur nuk ka SMTP.
# Në prodhim vendoseni "off", përndryshe kushdo mund ta ndryshojë fjalëkalimin e çdokujt.
SHOW_RESET_LINK = os.getenv("SHOW_RESET_LINK", "on").lower() in ("on", "1", "true", "yes")

# Kujtesat e flotës: sa ditë/km para afatit shfaqet paralajmërimi.
REMINDER_DAYS = int(os.getenv("REMINDER_DAYS", "30"))
REMINDER_KM = int(os.getenv("REMINDER_KM", "1000"))

UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
