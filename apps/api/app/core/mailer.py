"""メールの送信（MAIL_PROVIDER=none / smtp）。

- `none`: 送らない。送るはずだったものは `Mailer.outbox`（メモリ。最新 50 通）に残すだけで、
  ログには宛先と件名しか出さない（本文には再設定のリンクが入るため）。pytest はここから読む
- `smtp`: MAIL_SMTP_HOST / PORT / USER / PASSWORD / FROM。465 は SSL、それ以外は STARTTLS を試す。
  送れなければ False を返し、呼んだ側の応答は変えない（登録の有無を漏らさないため）

ルートでは `get_mailer(request)`（`app.state.mailer` に 1 つ置く）。
"""

import asyncio
import logging
import smtplib
import ssl
from collections import deque
from dataclasses import dataclass
from email.message import EmailMessage

from fastapi import Request

from app.config import Settings, get_app_settings

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class Mail:
    to: str
    subject: str
    body: str


class Mailer:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.outbox: deque[Mail] = deque(maxlen=50)

    @property
    def delivers(self) -> bool:
        """実際に届けるか（画面が「管理者に連絡」を出すかどうか）。"""
        return self.settings.MAIL_PROVIDER == "smtp" and bool(self.settings.MAIL_SMTP_HOST)

    async def send(self, to: str, subject: str, body: str) -> bool:
        mail = Mail(to=to, subject=subject, body=body)
        if not self.delivers:
            self.outbox.append(mail)
            log.info("MAIL_PROVIDER=none のため送りません: %s", subject)
            return False
        try:
            await asyncio.to_thread(self._send_smtp, mail)
        except (OSError, smtplib.SMTPException) as e:
            log.warning("メールを送れませんでした（%s）: %s", type(e).__name__, subject)
            return False
        return True

    def _send_smtp(self, mail: Mail) -> None:
        s = self.settings
        msg = EmailMessage()
        msg["From"] = s.MAIL_SMTP_FROM or s.MAIL_SMTP_USER or "atelier@localhost"
        msg["To"] = mail.to
        msg["Subject"] = mail.subject
        msg.set_content(mail.body)
        host = s.MAIL_SMTP_HOST or "localhost"
        context = ssl.create_default_context()
        if s.MAIL_SMTP_PORT == 465:
            smtp: smtplib.SMTP = smtplib.SMTP_SSL(
                host, s.MAIL_SMTP_PORT, context=context, timeout=15
            )
        else:
            smtp = smtplib.SMTP(host, s.MAIL_SMTP_PORT, timeout=15)
        with smtp:
            smtp.ehlo()
            if s.MAIL_SMTP_PORT != 465 and smtp.has_extn("starttls"):
                smtp.starttls(context=context)
                smtp.ehlo()
            if s.MAIL_SMTP_USER and s.MAIL_SMTP_PASSWORD:
                smtp.login(s.MAIL_SMTP_USER, s.MAIL_SMTP_PASSWORD)
            smtp.send_message(msg)


def get_mailer(request: Request) -> Mailer:
    mailer = getattr(request.app.state, "mailer", None)
    if mailer is None:
        mailer = request.app.state.mailer = Mailer(get_app_settings(request))
    return mailer
