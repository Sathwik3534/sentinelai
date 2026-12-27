"""The app's few mails. Plain text and no links, so that nobody gets used to clicking on links in mails like these."""

import logging
import smtplib
import ssl
from email.message import EmailMessage
from email.utils import formataddr, formatdate, make_msgid

from app.config import get_settings

log = logging.getLogger(__name__)

# By what someone asked for, and whether the address has an account. The page says the same either way: only the owner
# of the address may know.
TEXTS = {
    ("register", False): (
        "Your code for SentinelAI",
        "Your code is {code}\n\n"
        "Type it into the window where you are creating your account. It works for 10 minutes.\n\n"
        "That wasn't you? Then ignore this mail, and don't give the code to anyone. Without it there is no account.",
    ),
    ("register", True): (
        "You already have a SentinelAI account",
        "Someone wanted to create an account with this address, probably you. You already have one, so nothing has "
        "changed.\n\n"
        'Sign in with your password. If you don\'t know it any more, click "Forgot your password?" there.',
    ),
    ("reset", True): (
        "Your code for a new SentinelAI password",
        "Your code is {code}\n\n"
        "Type it into the window where you asked for a new password. It works for 10 minutes.\n\n"
        "That wasn't you? Then ignore this mail, and don't give the code to anyone. Without it your password stays.",
    ),
    ("reset", False): (
        "There is no SentinelAI account for this address",
        "Someone asked for a new password for this address, probably you. But there is no account for it. Maybe you "
        "signed up with another address?",
    ),
}
PASSWORD_CHANGED = (
    "Your SentinelAI password was changed",
    "Your SentinelAI account has a new password, and every device was signed out.\n\n"
    "That wasn't you? Then someone can read your mails. Change the password of your mailbox first, and then the one "
    'for SentinelAI with "Forgot your password?".',
)


def send(to: str, subject: str, text: str) -> bool:
    """False if that didn't work. The reason is in the log then."""
    s = get_settings()
    if not s.smtp_host:
        log.info(
            "no mail server, so this mail is only here", extra={"fields": {"to": to, "subject": subject, "text": text}}
        )
        return True

    sender = s.mail_from or s.smtp_user
    mail = EmailMessage()
    mail["From"], mail["To"], mail["Subject"] = formataddr(("SentinelAI", sender)), to, subject
    mail["Date"], mail["Message-ID"] = formatdate(), make_msgid(domain=sender.rpartition("@")[2])
    mail["Auto-Submitted"] = "auto-generated"  # so nobody's out-of-office reply comes back
    mail.set_content(text)
    try:
        # Encrypted from the first byte, and only to a server that proves its name: it gets a password and the codes
        with smtplib.SMTP_SSL(s.smtp_host, 465, timeout=10, context=ssl.create_default_context()) as server:
            server.login(s.smtp_user, s.smtp_password.get_secret_value())
            server.send_message(mail)
    except OSError as e:  # smtplib's own errors are OSErrors as well
        # Not the server's words, they can repeat the address
        fields = {"reason": type(e).__name__, "smtp_code": getattr(e, "smtp_code", None)}
        log.error("mail not sent", extra={"fields": fields})
        return False
    return True
