"""Write first-touch emails for the best leads into a file for a person to review.

Nothing here sends email. The original version saved drafts straight into a
mailbox, and when that API started returning empty responses the pipeline
logged it and carried on, so for two months the drafts quietly stopped
appearing. An empty or missing body is now an error the run reports.
"""
from . import llm

SYSTEM = """You write short first-touch sales emails for {seller}.
Rules: under 120 words. Plain text. Open with the specific event, not with us.
One sentence on why it matters to someone in their role. One question.
No flattery, no "I hope this finds you well", no bullet points, no sign-off block."""


class DraftError(Exception):
    pass


def write(lead: dict, contact: dict | None, icp: dict, complete=llm.complete) -> dict:
    who = f"{contact['name']}, {contact['title']}" if contact else "the head of food safety or quality"
    prompt = (
        f"Company: {lead['company']}\nEvent ({lead['kind']}, {lead['date']}): {lead['title']}\n"
        f"Details: {lead['summary']}\nWhy it matters: {lead['reason']}\n"
        f"Question to build around: {lead['angle']}\nWriting to: {who}\n\n"
        "Write the subject on the first line as 'Subject: ...', then a blank line, then the body."
    )
    text = complete(SYSTEM.format(seller=icp["seller"]), prompt, max_tokens=600).strip()
    subject, _, body = text.partition("\n")
    subject = subject.removeprefix("Subject:").strip()
    body = body.strip()
    if not subject or len(body) < 40:
        raise DraftError(f"draft for {lead['company']} came back empty or cut off")
    return {
        "to": contact["email"] if contact else "",
        "to_name": contact["name"] if contact else "",
        "company": lead["company"],
        "subject": subject,
        "body": body,
        "source_url": lead["url"],
    }


def to_markdown(drafts: list[dict]) -> str:
    parts = []
    for d in drafts:
        to = f"{d['to_name']} <{d['to']}>" if d["to"] else "(no contact found, look one up)"
        parts.append(f"## {d['company']}\n\nTo: {to}\nSubject: {d['subject']}\nSource: {d['source_url']}\n\n{d['body']}\n")
    return "\n---\n\n".join(parts) if parts else "No drafts this run.\n"
