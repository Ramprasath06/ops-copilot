"""Interactive AI ops assistant. GET = web UI, POST = diagnose a pasted log/alert."""
import base64
import json
import os
import urllib.request

HTML = """<!doctype html><meta charset=utf-8><title>Ops Copilot</title>
<body style="font-family:system-ui;max-width:720px;margin:2rem auto;padding:0 1rem">
<h2>Ops Copilot</h2>
<input id=t placeholder="access token" type=password style="width:100%;margin-bottom:8px">
<textarea id=m rows=8 style="width:100%" placeholder="Paste an error log or alert..."></textarea>
<button onclick=go()>Diagnose</button>
<pre id=o style="white-space:pre-wrap;background:#f4f4f4;padding:1rem;margin-top:1rem"></pre>
<script>
async function go(){
 o.textContent='Thinking...';
 const r=await fetch('',{method:'POST',headers:{'x-api-token':t.value},body:JSON.stringify({message:m.value})});
 const j=await r.json(); o.textContent=j.answer||j.error;
}
</script>"""

RULES = [
    ("out of memory", "Memory exhaustion. Check container/Lambda memory limits, look for leaks, raise limits or scale out."),
    ("timeout", "Timeout. Check downstream latency, security groups/NACLs, and raise the timeout only after finding the slow hop."),
    ("accessdenied", "IAM permission issue. Review the role policy and any SCP/permission boundary; use CloudTrail to find the denied action."),
    ("connection refused", "Service not listening or blocked. Verify the process, port, and security group rules."),
    ("disk", "Disk pressure. Find large files (du), rotate logs, expand the volume."),
    ("429", "Throttling. Add exponential backoff and check service quotas."),
]

SYSTEM = ("You are a senior DevOps/SRE assistant. Given a log or alert, reply with: "
          "1) likely root cause, 2) how to confirm, 3) fix, 4) how to prevent it. Be concise.")


def rule_based(text: str) -> str:
    low = text.lower()
    hits = [advice for key, advice in RULES if key in low]
    return "\n".join(hits) if hits else "No known pattern matched. Check recent deploys, metrics, and dependency health."


def ask_claude(text: str) -> str:
    body = json.dumps({
        "model": os.environ.get("CLAUDE_MODEL", "claude-sonnet-5-5"),
        "max_tokens": 600,
        "system": SYSTEM,
        "messages": [{"role": "user", "content": text[:6000]}],
    }).encode()
    req = urllib.request.Request(
        "https://api.anthropic.com/v1/messages", data=body,
        headers={"content-type": "application/json",
                 "x-api-key": os.environ["ANTHROPIC_API_KEY"],
                 "anthropic-version": "2023-06-01"})
    with urllib.request.urlopen(req, timeout=25) as resp:
        return json.load(resp)["content"][0]["text"]


def diagnose(text: str) -> str:
    if os.environ.get("ANTHROPIC_API_KEY"):
        try:
            return ask_claude(text)
        except (OSError, KeyError, ValueError, IndexError) as exc:  # fall back so the app stays useful
            return f"(AI unavailable: {exc})\n" + rule_based(text)
    return "(rule-based mode)\n" + rule_based(text)


def _resp(code, body, ctype="application/json"):
    return {"statusCode": code, "headers": {"content-type": ctype},
            "body": body if ctype == "text/html" else json.dumps(body)}


def handler(event, context):
    method = event["requestContext"]["http"]["method"]
    if method == "GET":
        return _resp(200, HTML, "text/html")
    headers = {k.lower(): v for k, v in event.get("headers", {}).items()}
    if headers.get("x-api-token") != os.environ.get("APP_TOKEN"):
        return _resp(401, {"error": "unauthorized"})
    raw = event.get("body") or "{}"
    if event.get("isBase64Encoded"):
        raw = base64.b64decode(raw).decode()
    message = json.loads(raw).get("message", "").strip()
    if not message:
        return _resp(400, {"error": "message required"})
    return _resp(200, {"answer": diagnose(message)})
