"""How a mail leaves the app: encrypted, to a server that has proven its name. Or into the log if there is no server."""

import json
import smtplib
import ssl

import pytest
from pydantic import SecretStr

from app.config import get_settings
from tests.conftest import EMAIL, real_send
from tests.test_logs import lines  # noqa: F401  (a fixture)


@pytest.fixture
def server(monkeypatch):
    """Stands for the mail server and writes down what happens to it."""
    seen = []

    class Server:
        def __init__(self, host, port, *, timeout, context):
            seen.append(("connect", host, port))
            assert timeout <= 10  # someone is waiting for the page
            assert context.verify_mode is ssl.CERT_REQUIRED and context.check_hostname

        def __enter__(self):
            return self

        def __exit__(self, *_):
            seen.append(("quit",))

        def login(self, user, password):
            seen.append(("login", user, password))

        def send_message(self, message):
            seen.append(("mail", message))

    monkeypatch.setattr(smtplib, "SMTP_SSL", Server)
    settings = {"smtp_host": "smtp.example.com", "smtp_user": "me@example.com", "smtp_password": SecretStr("s3cret")}
    for name, value in settings.items():
        monkeypatch.setattr(get_settings(), name, value)
    return seen


def test_a_mail_goes_out_encrypted_and_stays_out_of_the_log(server, lines):  # noqa: F811
    real_send(EMAIL, "Your code", "It is ABCD-EFGH")
    connect, login, (_, sent), quit_ = server
    assert connect == ("connect", "smtp.example.com", 465)
    assert (login, quit_) == (("login", "me@example.com", "s3cret"), ("quit",))
    assert (sent["From"], sent["To"], sent["Subject"]) == ("SentinelAI <me@example.com>", EMAIL, "Your code")
    assert sent["Date"] and sent["Message-ID"].endswith("@example.com>")  # without them, many servers call it spam
    assert sent["Auto-Submitted"] == "auto-generated"  # or out-of-office replies come back
    assert sent.get_content_type() == "text/plain" and sent.get_content() == "It is ABCD-EFGH\n"
    assert lines() == []


def test_the_sender_can_differ_from_the_login(server, monkeypatch):
    monkeypatch.setattr(get_settings(), "mail_from", "app@example.org")
    real_send(EMAIL, "x", "y")
    assert server[2][1]["From"] == "SentinelAI <app@example.org>"


def test_without_a_mail_server_the_mail_is_in_the_log(lines):  # noqa: F811
    real_send(EMAIL, "Your code", "It is ABCD-EFGH")
    (entry,) = map(json.loads, lines())
    assert (entry["to"], entry["subject"], entry["text"]) == (EMAIL, "Your code", "It is ABCD-EFGH")


def test_the_page_learns_where_the_mail_is(client, monkeypatch):
    for host, in_log in (("", True), ("smtp.example.com", False)):
        monkeypatch.setattr(get_settings(), "smtp_host", host)
        assert client.post("/api/auth/forgot", json={"email": EMAIL}).json()["in_log"] is in_log


@pytest.mark.parametrize(
    ("error", "code"),
    [
        (smtplib.SMTPRecipientsRefused({EMAIL: (550, b"no such user")}), None),
        (smtplib.SMTPAuthenticationError(535, f"wrong password for {EMAIL}".encode()), 535),
        (ssl.SSLCertVerificationError(1, "self-signed certificate"), None),
        (TimeoutError(), None),
    ],
)
def test_a_failure_is_logged_without_the_address(server, monkeypatch, lines, error, code):  # noqa: F811
    def fails(*_):
        raise error

    monkeypatch.setattr(smtplib.SMTP_SSL, "login", fails)
    assert real_send(EMAIL, "Your code", "It is ABCD-EFGH") is False
    (entry,) = map(json.loads, lines())
    assert (entry["level"], entry["reason"], entry["smtp_code"]) == ("error", type(error).__name__, code)
    assert EMAIL not in lines()[0] and "ABCD" not in lines()[0]
