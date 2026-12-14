import sys

sys.path.insert(0, "app/chat")
import handler


def test_rule_based_match():
    assert "IAM" in handler.rule_based("AccessDenied on s3:GetObject")


def test_rule_based_default():
    assert "No known pattern" in handler.rule_based("all good")


def test_unauthorized(monkeypatch):
    monkeypatch.setenv("APP_TOKEN", "secret")
    ev = {"requestContext": {"http": {"method": "POST"}}, "headers": {}, "body": "{}"}
    assert handler.handler(ev, None)["statusCode"] == 401


def test_diagnose_ok(monkeypatch):
    monkeypatch.setenv("APP_TOKEN", "secret")
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    ev = {"requestContext": {"http": {"method": "POST"}},
          "headers": {"x-api-token": "secret"}, "body": '{"message":"request timeout"}'}
    assert handler.handler(ev, None)["statusCode"] == 200
