"""Rivendosja e fjalëkalimit dhe formulari i kontaktit."""
import hashlib
import logging
import secrets
import smtplib
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage

import jwt

from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials
from pydantic import BaseModel, EmailStr, Field

from .. import config, db
from ..security import bearer, hash_password

router = APIRouter(prefix="/api")
log = logging.getLogger("rentacar")


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _utcnow() -> datetime:
    # SQL Server ruan DATETIME2 pa zonë kohore; përdorim UTC kudo.
    return datetime.now(timezone.utc).replace(tzinfo=None)


def send_email(to: str, subject: str, text: str) -> bool:
    """Dërgon email nëse SMTP është konfiguruar në .env. Kthen False kur nuk ka SMTP."""
    if not config.SMTP_HOST:
        return False
    msg = EmailMessage()
    msg["From"], msg["To"], msg["Subject"] = config.SMTP_FROM, to, subject
    msg.set_content(text)
    try:
        with smtplib.SMTP(config.SMTP_HOST, config.SMTP_PORT, timeout=10) as smtp:
            smtp.starttls()
            if config.SMTP_USER:
                smtp.login(config.SMTP_USER, config.SMTP_PASSWORD)
            smtp.send_message(msg)
        return True
    except (smtplib.SMTPException, OSError):
        log.exception("Email could not be sent")
        return False


# ---------- Rivendosja e fjalëkalimit ----------

class ForgotIn(BaseModel):
    email: EmailStr


class ResetIn(BaseModel):
    token: str = Field(min_length=20, max_length=200)
    password: str = Field(min_length=8, max_length=100)


GENERIC_REPLY = "If an account exists for this email, we have sent a link to reset the password."


@router.post("/auth/forgot-password")
def forgot_password(body: ForgotIn):
    user = db.query_one("SELECT id, full_name, email FROM users WHERE email = ? AND is_active = 1", body.email.lower())
    # E njëjta përgjigje edhe kur email-i nuk ekziston – që të mos zbulohet kush ka llogari.
    reply = {"message": GENERIC_REPLY}
    if not user:
        return reply

    token = secrets.token_urlsafe(32)
    db.execute("UPDATE password_resets SET used_at = SYSUTCDATETIME() WHERE user_id = ? AND used_at IS NULL", user["id"])
    db.execute("INSERT INTO password_resets (user_id, token_hash, expires_at) VALUES (?, ?, ?)",
               user["id"], _hash(token), _utcnow() + timedelta(minutes=config.RESET_TOKEN_MINUTES))
    link = f"{config.APP_URL}/reset-password.html?token={token}"

    sent = send_email(
        user["email"], "RentACar – reset your password",
        f"Hi {user['full_name']},\n\nOpen this link to choose a new password "
        f"(valid for {config.RESET_TOKEN_MINUTES} minutes):\n{link}\n\n"
        "If you did not ask for this, you can ignore this email.",
    )
    if not sent:
        log.warning("Password reset link for %s: %s", user["email"], link)
        if config.SHOW_RESET_LINK:
            reply["demo_link"] = f"reset-password.html?token={token}"
    return reply


@router.post("/auth/reset-password")
def reset_password(body: ResetIn):
    row = db.query_one(
        """SELECT pr.id, pr.user_id FROM password_resets pr JOIN users u ON u.id = pr.user_id
           WHERE pr.token_hash = ? AND pr.used_at IS NULL AND pr.expires_at > SYSUTCDATETIME() AND u.is_active = 1""",
        _hash(body.token))
    if not row:
        raise HTTPException(400, "This reset link is invalid or has expired. Please ask for a new one.")
    db.execute("UPDATE users SET password_hash = ? WHERE id = ?", hash_password(body.password), row["user_id"])
    db.execute("UPDATE password_resets SET used_at = SYSUTCDATETIME() WHERE user_id = ? AND used_at IS NULL",
               row["user_id"])
    return {"ok": True}


# ---------- Formulari i kontaktit ----------

class ContactIn(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    email: EmailStr
    subject: str = Field(min_length=2, max_length=150)
    message: str = Field(min_length=5, max_length=2000)


def _optional_user_id(creds: HTTPAuthorizationCredentials | None = Depends(bearer)) -> int | None:
    """Nëse dërguesi është i kyçur, mesazhi lidhet me llogarinë e tij (jo e detyrueshme)."""
    if creds is None:
        return None
    try:
        return int(jwt.decode(creds.credentials, config.JWT_SECRET, algorithms=["HS256"])["sub"])
    except (jwt.PyJWTError, KeyError, ValueError):
        return None


@router.post("/contact")
def contact(body: ContactIn, user_id: int | None = Depends(_optional_user_id)):
    db.insert(
        "INSERT INTO contact_messages (name, email, subject, message, user_id) VALUES (?, ?, ?, ?, ?)",
        body.name.strip(), body.email.lower(), body.subject.strip(), body.message.strip(), user_id,
    )
    return {"message": "Thank you! Your message was received. We will reply by email within one working day."}
