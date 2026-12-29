import html
import logging
import smtplib
import ssl
from email.message import EmailMessage

from ..config import get_settings
from . import settings_store

log = logging.getLogger(__name__)


class MailError(Exception):
    """The message is safe to show to an administrator."""


def configured() -> bool:
    c = settings_store.email()
    return bool(c.get("host") and c.get("from_address"))


def send(to: str, subject: str, items: list[dict], intro: str = "", footer: str = "") -> None:
    """items: [{title, body, link}] where link is a path inside the app or a full URL."""
    c = settings_store.email()
    if not (c.get("host") and c.get("from_address")):
        raise MailError("Email is not set up.")
    base = get_settings().app_url.rstrip("/")

    def url(link):
        return link if link.startswith("http") else base + link

    msg = EmailMessage()
    msg["Subject"], msg["From"], msg["To"] = subject.replace("\n", " ").replace("\r", " ")[:200], f"JOB HUNT <{c['from_address']}>", to
    plain = [intro, ""] if intro else []
    rich = f"<p style='margin:0 0 20px'>{html.escape(intro)}</p>" if intro else ""
    for i in items:
        plain += [i["title"], i.get("body", ""), url(i["link"]) if i.get("link") else "", ""]
        title = html.escape(i["title"])
        if i.get("link"):
            title = f"<a href='{html.escape(url(i['link']), quote=True)}' style='color:#1e2a5e'>{title}</a>"
        rich += f"<div style='border-top:1px solid #e3e6f0;padding:14px 0'><strong>{title}</strong><div style='color:#4a5270;margin-top:4px'>{html.escape(i.get('body', ''))}</div></div>"
    foot = footer or "Change what you receive in Settings, under Notifications."
    msg.set_content("\n".join(plain + [foot]))
    msg.add_alternative(f"<div style='font:15px/1.5 Segoe UI,Arial,sans-serif;color:#151b3b;max-width:560px;margin:auto;padding:24px'><h1 style='font-size:18px;color:#1e2a5e'>JOB HUNT</h1>"
                        f"{rich}<p style='color:#6b7291;font-size:13px;border-top:1px solid #e3e6f0;padding-top:14px'>{html.escape(foot)}</p></div>", subtype="html")
    port, mode = int(c.get("port") or 587), c.get("security", "starttls")
    try:
        ctx = ssl.create_default_context()
        smtp = smtplib.SMTP_SSL(c["host"], port, timeout=20, context=ctx) if mode == "ssl" else smtplib.SMTP(c["host"], port, timeout=20)
        with smtp:
            if mode == "starttls":
                smtp.starttls(context=ctx)
            if c.get("username"):
                smtp.login(c["username"], c.get("password", ""))
            smtp.send_message(msg)
    except smtplib.SMTPAuthenticationError:
        raise MailError("The mail server rejected the username or password. Gmail needs an app password, not your normal one.") from None
    except (smtplib.SMTPException, OSError, ssl.SSLError) as e:
        log.warning("Mail failed: %s", type(e).__name__)
        raise MailError("Could not send through the mail server. Check the server name, port and security type.") from None
