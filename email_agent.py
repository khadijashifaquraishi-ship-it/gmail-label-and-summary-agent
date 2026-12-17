"""
Khadija's inbox agent.

WHAT IT DOES
  1. Finds recent inbox threads that have no Agent/ label yet.
  2. Labels them School / Jobs / Banking / Security / Shopping (labels you already have).
  3. Lists junk CANDIDATES (promotions) in the summary. It never trashes anything.
  4. Writes a short summary (needs reply, deadlines, security alerts) and saves it
     as a Gmail DRAFT addressed to you. It never sends anything.

SAFETY RULES (enforced by this code, not just by a prompt)
  The only Gmail calls used are: labels.list, threads.list, threads.get,
  threads.modify (adds an Agent/ label only), drafts.create (draft to yourself).
  There is no code path for send, reply, forward, trash, delete or unsubscribe.
  Note: Google's gmail.modify permission is broader than this code. The limit
  is the code, so do not add calls to it without deciding that on purpose.

SETUP (once)
  1. console.cloud.google.com -> new project -> enable "Gmail API".
  2. OAuth consent screen (External, add yourself as a test user).
  3. Credentials -> Create OAuth client ID -> Desktop app -> download as credentials.json
     into this folder.
  4. pip install google-api-python-client google-auth-oauthlib anthropic
  5. export ANTHROPIC_API_KEY=...   (only needed for the written summary)
  6. python email_agent.py          (first run opens a browser to approve access)

SCHEDULE 7:47am Dubai time (= 03:47 UTC), on a machine that is on at that time:
  47 3 * * *  cd /path/to/folder && /usr/bin/python3 email_agent.py
  (If the machine's clock is set to Dubai time, use: 47 7 * * *)
"""
import base64
import os
import re
from email.message import EmailMessage

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build

SCOPES = ["https://www.googleapis.com/auth/gmail.modify"]
LOOKBACK = "newer_than:2d"
MODEL = os.environ.get("CLAUDE_MODEL", "claude-sonnet-4-6")

# Order matters: first match wins. Security is checked first so alerts are never buried.
RULES = [
    ("Agent/Security", r"security alert|new sign-in|shared some google account data|"
                       r"review your google account|verify your|password|accounts\.google\.com|"
                       r"noreply-accounts@google|tm\.openai\.com"),
    ("Agent/Banking", r"emiratesnbd|bank|statement|transaction advice|transfer to"),
    ("Agent/School", r"instructure\.com|canvas|curtin|harvard|\.edu"),
    ("Agent/Jobs", r"linkedin\.com|is hiring|jobs? you may be interested|recruit|internship"),
    ("Agent/Shopping", r"shein|temu|amazon|noon\.com|refund|return order|order|delivery"),
]
LABEL_NAMES = [name for name, _ in RULES]


def get_service():
    creds = None
    if os.environ.get("GOOGLE_TOKEN_JSON"):      # used by GitHub Actions
        import json
        creds = Credentials.from_authorized_user_info(
            json.loads(os.environ["GOOGLE_TOKEN_JSON"]), SCOPES)
        if not creds.valid:
            creds.refresh(Request())
        return build("gmail", "v1", credentials=creds)
    if os.path.exists("token.json"):
        creds = Credentials.from_authorized_user_file("token.json", SCOPES)
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            flow = InstalledAppFlow.from_client_secrets_file("credentials.json", SCOPES)
            creds = flow.run_local_server(port=0)
        with open("token.json", "w") as f:
            f.write(creds.to_json())
    return build("gmail", "v1", credentials=creds)


def label_ids(service):
    labels = service.users().labels().list(userId="me").execute().get("labels", [])
    by_name = {l["name"]: l["id"] for l in labels}
    missing = [n for n in LABEL_NAMES if n not in by_name]
    if missing:
        raise SystemExit(f"Missing Gmail labels (create them first): {missing}")
    return by_name


def header(msg, name):
    for h in msg["payload"].get("headers", []):
        if h["name"].lower() == name.lower():
            return h["value"]
    return ""


def list_threads(service, query):
    out, token = [], None
    while True:
        r = service.users().threads().list(userId="me", q=query, pageToken=token,
                                           maxResults=100).execute()
        out += r.get("threads", [])
        token = r.get("nextPageToken")
        if not token or len(out) >= 300:
            return out


def classify(sender, subject):
    text = f"{sender} {subject}".lower()
    if "games-discovery" in text:     # LinkedIn games are clutter, not jobs
        return None
    for label, pattern in RULES:
        if re.search(pattern, text):
            return label
    return None


def run():
    service = get_service()
    ids = label_ids(service)

    exclude = " ".join(f'-label:"{n}"' for n in LABEL_NAMES)
    threads = list_threads(service, f"in:inbox {LOOKBACK} {exclude}")

    labelled, unsorted, junk = [], [], []
    for t in threads:
        th = service.users().threads().get(userId="me", id=t["id"], format="metadata",
                                           metadataHeaders=["From", "Subject", "Date"]).execute()
        msg = th["messages"][-1]
        sender, subject, date = header(msg, "From"), header(msg, "Subject"), header(msg, "Date")
        label = classify(sender, subject)
        row = {"from": sender, "subject": subject, "date": date, "label": label}
        if label:
            service.users().threads().modify(
                userId="me", id=t["id"], body={"addLabelIds": [ids[label]]}).execute()
            labelled.append(row)
        elif "CATEGORY_PROMOTIONS" in msg.get("labelIds", []):
            junk.append(row)          # candidate only; never trashed by this agent
        else:
            unsorted.append(row)

    summary = write_summary(labelled, unsorted, junk)
    save_draft(service, summary)
    print(summary)


def write_summary(labelled, unsorted, junk):
    lines = ["LABELLED:"] + [f"- [{r['label']}] {r['from']} | {r['subject']} | {r['date']}"
                             for r in labelled]
    lines += ["UNSORTED:"] + [f"- {r['from']} | {r['subject']} | {r['date']}" for r in unsorted]
    lines += ["JUNK CANDIDATES (not touched):"] + [f"- {r['from']} | {r['subject']}"
                                                  for r in junk[:40]]
    raw = "\n".join(lines)
    if not os.environ.get("ANTHROPIC_API_KEY"):
        return raw
    import anthropic
    client = anthropic.Anthropic()
    prompt = (
        "You write a short daily inbox summary for Khadija. Use only the email list below "
        "(subjects, senders, dates). Sections, in this order: Needs a reply, Deadlines, "
        "Security alerts, Junk candidates to approve. Be brief. If a deadline or date is "
        "not in the data, write 'unknown'. Never invent facts. Do not suggest acting on "
        "anything without her approval.\n\n" + raw)
    r = client.messages.create(model=MODEL, max_tokens=800,
                               messages=[{"role": "user", "content": prompt}])
    return r.content[0].text


def save_draft(service, text):
    me = service.users().getProfile(userId="me").execute()["emailAddress"]
    m = EmailMessage()
    m["To"] = me
    m["Subject"] = "Daily inbox summary"
    m.set_content(text)
    raw = base64.urlsafe_b64encode(m.as_bytes()).decode()
    service.users().drafts().create(userId="me", body={"message": {"raw": raw}}).execute()


if __name__ == "__main__":
    run()
