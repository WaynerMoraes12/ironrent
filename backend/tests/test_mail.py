import json

import httpx

from app.mail import Message, ResendMailer


def test_resend_mailer_sends_expected_request():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["auth"] = request.headers["Authorization"]
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, json={"id": "email_1"})

    mailer = ResendMailer("re_teste", "IronRent <nao-responda@ironrent.com.br>", httpx.Client(transport=httpx.MockTransport(handler)))
    mailer.send(Message(to="pessoa@exemplo.com", subject="Assunto", text="Corpo"))
    assert seen["url"] == "https://api.resend.com/emails"
    assert seen["auth"] == "Bearer re_teste"
    assert seen["body"] == {
        "from": "IronRent <nao-responda@ironrent.com.br>", "to": ["pessoa@exemplo.com"], "subject": "Assunto", "text": "Corpo",
    }


def test_resend_mailer_raises_on_error_and_send_swallows(monkeypatch):
    from app import mail

    failing = ResendMailer("re_teste", "x@y.z", httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(500))))
    monkeypatch.setattr(mail, "get_mailer", lambda: failing)
    assert mail.send("pessoa@exemplo.com", "Assunto", "Corpo") is False
