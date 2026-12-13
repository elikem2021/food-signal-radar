import html
import os
import smtplib
from email.mime.text import MIMEText

LABELS = {"high": "Worth a call this week", "medium": "Keep an eye on", "low": "Market context"}
KIND = {"recall": "Recall", "warning_letter": "Warning letter", "news": "News", "hire": "New hire"}


def render(scored: list[dict], summary: dict) -> str:
    e = html.escape
    out = [
        "<html><body style='font-family:Arial,sans-serif;max-width:760px;color:#222'>",
        f"<h2 style='margin-bottom:4px'>Food signal radar, {e(summary['date'])}</h2>",
        f"<p style='color:#666;margin-top:0'>{summary['counts']['new']} new signals from "
        f"{summary['counts']['sources_ok']} of {summary['counts']['sources']} sources.</p>",
    ]
    if summary["errors"]:
        out.append("<p style='background:#fff3cd;padding:8px'><b>Problems this run:</b><br>"
                   + "<br>".join(e(x) for x in summary["errors"][:10]) + "</p>")
    for fit in ("high", "medium", "low"):
        rows = [s for s in scored if s["fit"] == fit]
        if not rows:
            continue
        out.append(f"<h3>{LABELS[fit]} ({len(rows)})</h3>")
        for s in rows[:40]:
            out.append(
                "<div style='border-left:3px solid #999;padding:4px 10px;margin:10px 0'>"
                f"<div style='font-size:12px;color:#666'>{KIND.get(s['kind'], s['kind'])} · {e(s['source'])} · "
                f"{e(s['date'])} · severity {s['severity']}</div>"
                f"<div><a href='{e(s['url'])}'>{e(s['title'])}</a></div>"
                f"<div><b>{e(s['company'] or 'Company not named')}</b> {e(s['reason'])}</div>"
                + (f"<div style='color:#444'><i>Ask:</i> {e(s['angle'])}</div>" if s.get("angle") else "")
                + "</div>"
            )
    out.append("</body></html>")
    return "\n".join(out)


def send(subject: str, body_html: str) -> bool:
    host = os.environ.get("SMTP_HOST")
    if not host:
        return False
    msg = MIMEText(body_html, "html")
    msg["Subject"] = subject
    msg["From"] = os.environ["DIGEST_FROM"]
    msg["To"] = os.environ["DIGEST_TO"]
    with smtplib.SMTP(host, int(os.environ.get("SMTP_PORT", "587")), timeout=30) as smtp:
        smtp.starttls()
        smtp.login(os.environ["SMTP_USER"], os.environ["SMTP_PASSWORD"])
        smtp.send_message(msg)
    return True
