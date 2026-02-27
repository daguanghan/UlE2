from __future__ import annotations

from email.message import EmailMessage
import smtplib

from app.config import get_settings


def send_invite_request_email(payload: dict) -> bool:
    settings = get_settings()
    if not settings.invite_admin_email:
        return False
    if not settings.app_smtp_host or not settings.app_smtp_user or not settings.app_smtp_pass:
        return False

    subject = "UltraEvolve 邀请码申请"
    body_lines = [
        "收到新的邀请码申请：",
        f"邮箱: {payload.get('email', '')}",
        f"姓名: {payload.get('name', '')}",
        f"机构: {payload.get('organization', '')}",
        f"备注: {payload.get('note', '')}",
    ]
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = settings.app_smtp_from or settings.app_smtp_user
    msg["To"] = settings.invite_admin_email
    msg.set_content("\n".join(body_lines))

    if settings.app_smtp_port == 465:
        with smtplib.SMTP_SSL(settings.app_smtp_host, settings.app_smtp_port) as server:
            server.login(settings.app_smtp_user, settings.app_smtp_pass)
            server.send_message(msg)
    else:
        with smtplib.SMTP(settings.app_smtp_host, settings.app_smtp_port) as server:
            server.starttls()
            server.login(settings.app_smtp_user, settings.app_smtp_pass)
            server.send_message(msg)
    return True
