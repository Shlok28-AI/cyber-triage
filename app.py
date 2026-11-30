"""
Cyber First Aid Clinic — Enterprise Edition
============================================
Automated Tier-1 SOC for individuals and small businesses.

Architecture:
  • Guardrail  : TF-IDF + Logistic Regression (scikit-learn)
  • Communicator: Google Gemini (google-genai)
  • Webhooks   : Slack / Discord / custom IT alerting
  • OSINT Mock : Simulated breach-exposure lookup
  • PDF Reports: FPDF2-generated downloadable incident reports
"""

import os
import json
import datetime
import threading
import io
import logging
from pathlib import Path

import joblib
import numpy as np
import requests
from dotenv import load_dotenv
from flask import Flask, request, jsonify, render_template, send_file
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import LabelEncoder
from fpdf import FPDF

# ── Google Generative AI ──────────────────────────────────────────────────────
try:
    from google import genai as google_genai
    GENAI_AVAILABLE = True
except ImportError:
    GENAI_AVAILABLE = False

# ── Bootstrap ────────────────────────────────────────────────────────────────
load_dotenv()
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

app = Flask(__name__)

MODEL_PATH = Path("model/triage_pipeline.joblib")
MODEL_PATH.parent.mkdir(exist_ok=True)

# ═════════════════════════════════════════════════════════════════════════════
#  SECTION 1 — INCIDENT PROTOCOLS (Hardcoded, Hallucination-Proof)
# ═════════════════════════════════════════════════════════════════════════════

INCIDENT_PROTOCOLS = {
    "account_takeover": {
        "label": "Account Takeover",
        "severity": "HIGH",
        "critical": True,
        "color": "#f97316",
        "steps": [
            "Immediately change the compromised account password from a DIFFERENT, trusted device.",
            "Revoke all active sessions — look for 'Sign out everywhere' or 'Active sessions' in account settings.",
            "Enable Multi-Factor Authentication (MFA/2FA) using an authenticator app (e.g. Google Authenticator, Authy), NOT SMS.",
            "Check 'Account Activity' or 'Login History' and record all unrecognized locations, IPs, and timestamps.",
            "Audit account recovery options (email, phone number, security questions) — attackers often change these.",
            "Change passwords on any other accounts that share the same password.",
            "Notify your contacts that your account was compromised — attackers may have sent phishing messages from it.",
            "File a report with the platform's official abuse/support team and retain the case number.",
            "If financial data was accessible, contact your bank/card issuer immediately.",
            "Document everything: screenshots, dates, times — for insurance or law enforcement.",
        ],
    },
    "malware_ransomware": {
        "label": "Malware / Ransomware",
        "severity": "CRITICAL",
        "critical": True,
        "color": "#ef4444",
        "steps": [
            "ISOLATE IMMEDIATELY: Disconnect the device from all networks (unplug Ethernet, disable Wi-Fi, disable Bluetooth).",
            "Do NOT power off the device — volatile memory may contain forensic evidence and decryption keys.",
            "Do NOT pay the ransom — payment does not guarantee file recovery and funds criminal operations.",
            "Photograph ransom notes and error messages with another device for documentation.",
            "Identify the ransomware strain using ID Ransomware (https://id-ransomware.malwarehunterteam.com) from another device.",
            "Check No More Ransom (https://www.nomoreransom.org) for free, official decryption tools.",
            "Restore files from the most recent clean, offline backup (verify it is not also encrypted before connecting).",
            "If no backup exists, preserve encrypted files — decryptors may be released in the future.",
            "After isolation, run a full scan with a reputable offline antivirus rescue disk (e.g. Kaspersky Rescue Disk, ESET SysRescue).",
            "Perform a clean OS reinstall if the infection cannot be fully verified as removed.",
            "Report to: IC3.gov (USA), Action Fraud (UK), or your national cybercrime authority.",
        ],
    },
    "phishing_social_engineering": {
        "label": "Phishing / Social Engineering",
        "severity": "MEDIUM",
        "critical": False,
        "color": "#eab308",
        "steps": [
            "Do NOT click any links or open any attachments in the suspicious message.",
            "Do NOT reply to or interact with the sender in any way.",
            "If you already clicked a link: close the browser tab immediately and clear browser cache and cookies.",
            "If you entered credentials: change those passwords immediately on the legitimate site.",
            "Verify the sender's email address carefully — look for subtle misspellings (e.g. paypa1.com vs paypal.com).",
            "Report the phishing email: In Gmail use 'Report Phishing'; in Outlook use 'Report Message'.",
            "Forward phishing emails to: phishing@apwg.org and reportphishing@antiphishing.org.",
            "Warn colleagues if the phishing appears targeted at your organization (spear phishing).",
            "Run a malware scan if any attachments were opened.",
            "Enable advanced phishing protection in your email client settings.",
        ],
    },
    "financial_fraud": {
        "label": "Financial Fraud",
        "severity": "CRITICAL",
        "critical": True,
        "color": "#ef4444",
        "steps": [
            "Contact your bank or card issuer IMMEDIATELY using the number on the back of your card — not a number from any email.",
            "Request an emergency card freeze or cancellation of compromised cards.",
            "Ask your bank to initiate a chargeback or fraud dispute for unauthorized transactions.",
            "Change your online banking password and PIN from a trusted device.",
            "Enable transaction alerts and 2FA on all financial accounts.",
            "Review ALL recent transactions — fraudulent charges may be spread across multiple smaller amounts.",
            "File a report with your national fraud authority: FTC (ftc.gov/reportfraud in USA), Action Fraud (UK).",
            "Place a fraud alert or credit freeze with the major credit bureaus (Equifax, Experian, TransUnion).",
            "Check your credit report for unauthorized new accounts or inquiries.",
            "Keep a detailed log of all transactions, correspondence, and case numbers for insurance claims.",
        ],
    },
    "data_breach_exposure": {
        "label": "Data Breach / Exposure",
        "severity": "HIGH",
        "critical": True,
        "color": "#f97316",
        "steps": [
            "Identify exactly what data was exposed: credentials, PII, financial, health records, IP.",
            "Change passwords for ALL accounts linked to the exposed email address.",
            "Enable MFA on every account that supports it.",
            "Check Have I Been Pwned (https://haveibeenpwned.com) for all affected email addresses.",
            "If health data was exposed: contact your healthcare provider and review your insurance claims for fraud.",
            "If SSN/National ID was exposed: place a credit freeze immediately with all three bureaus.",
            "Notify affected individuals if you are a business owner — most jurisdictions require breach notification.",
            "Consult a data protection attorney if the breach involves customer or employee data (GDPR, HIPAA implications).",
            "Monitor your accounts and credit reports for suspicious activity for at least 12 months.",
            "Report to your national data protection authority (FTC, ICO, CNIL, etc.).",
        ],
    },
    "unauthorized_access": {
        "label": "Unauthorized System Access",
        "severity": "CRITICAL",
        "critical": True,
        "color": "#ef4444",
        "steps": [
            "Immediately change all administrator and user passwords on the affected systems.",
            "Revoke and regenerate all API keys, tokens, and service account credentials.",
            "Enable account lockout policies and review firewall rules — block the attacker's IP range if identified.",
            "Capture and preserve system logs before they are overwritten (Event Viewer, auth.log, syslog).",
            "Audit all user accounts — look for newly created accounts or privilege escalations.",
            "Check for persistence mechanisms: scheduled tasks, cron jobs, startup entries, new services.",
            "Scan for web shells if a web server was compromised.",
            "Isolate the affected system from the network if active intrusion is suspected.",
            "Engage a professional Incident Response team or your MSSP if available.",
            "File a police report and report to CISA (USA) or NCSC (UK) if critical infrastructure is involved.",
        ],
    },
    "ddos_service_disruption": {
        "label": "DDoS / Service Disruption",
        "severity": "HIGH",
        "critical": False,
        "color": "#f97316",
        "steps": [
            "Contact your hosting provider or ISP immediately — they have upstream mitigation capabilities.",
            "Enable DDoS protection on your CDN (Cloudflare, AWS Shield, Azure DDoS Protection).",
            "Activate rate limiting and IP-based blocking at your web application firewall (WAF).",
            "Temporarily enable 'Under Attack Mode' in Cloudflare or equivalent service.",
            "Document the attack: capture traffic logs, timestamps, source IPs if possible.",
            "Do not attempt to contact or negotiate with attackers.",
            "Identify if the DDoS is covering another simultaneous attack (distraction tactic) — monitor all systems.",
            "Report to your national cybercrime authority and consider involving your ISP's abuse team.",
            "After mitigation, conduct a post-incident review and harden infrastructure.",
            "Implement anycast network diffusion and scrubbing centers for future resilience.",
        ],
    },
    "insider_threat": {
        "label": "Insider Threat",
        "severity": "HIGH",
        "critical": True,
        "color": "#f97316",
        "steps": [
            "Do NOT alert the suspected insider — this could trigger data destruction or escalation.",
            "Escalate to HR, Legal, and senior management immediately and confidentially.",
            "Preserve and copy all digital evidence before taking any action on accounts.",
            "Engage your legal team — insider threat investigations have strict legal requirements.",
            "Audit the suspected user's recent access logs, file transfers, emails, and print jobs.",
            "Implement a litigation hold on all relevant data — do not delete anything.",
            "Prepare to revoke access simultaneously across all systems when ready to act.",
            "Follow your organization's Acceptable Use Policy and HR disciplinary procedures.",
            "Engage a digital forensics professional to handle evidence collection properly.",
            "Report to law enforcement if data theft or sabotage is confirmed.",
        ],
    },
}

# Map labels to protocol keys
LABEL_TO_PROTOCOL = {v["label"]: k for k, v in INCIDENT_PROTOCOLS.items()}

# ═════════════════════════════════════════════════════════════════════════════
#  SECTION 2 — TRAINING DATA & ML MODEL
# ═════════════════════════════════════════════════════════════════════════════

TRAINING_DATA = [
    # account_takeover
    ("Someone logged into my email account from another country", "Account Takeover"),
    ("My Instagram was hacked and the password was changed", "Account Takeover"),
    ("I received a login notification I didn't recognize", "Account Takeover"),
    ("My account is sending spam emails I didn't write", "Account Takeover"),
    ("I can't log in to my account anymore, password was changed", "Account Takeover"),
    ("Someone changed my recovery email and phone number", "Account Takeover"),
    ("My Google account has a strange sign in from Russia", "Account Takeover"),
    ("My Facebook profile is posting things I never posted", "Account Takeover"),
    ("Unauthorized login to my Netflix account", "Account Takeover"),
    ("I got a security alert that my account was accessed in another state", "Account Takeover"),
    ("My Twitter account was taken over and is tweeting on its own", "Account Takeover"),
    ("Someone locked me out of my own email account", "Account Takeover"),
    # malware_ransomware
    ("All my files have been encrypted and there's a ransom note", "Malware / Ransomware"),
    ("My computer is showing a ransom demand for Bitcoin", "Malware / Ransomware"),
    ("I downloaded a file and now my computer is slow with pop-ups", "Malware / Ransomware"),
    ("A virus has locked all my documents and wants payment", "Malware / Ransomware"),
    ("My files have a strange extension and won't open", "Malware / Ransomware"),
    ("Ransomware encrypted everything on my hard drive", "Malware / Ransomware"),
    ("I opened an email attachment and now I have malware", "Malware / Ransomware"),
    ("My antivirus detected a trojan and can't remove it", "Malware / Ransomware"),
    ("There's a message saying my files are held hostage", "Malware / Ransomware"),
    ("Spyware is installed on my computer watching everything", "Malware / Ransomware"),
    ("My desktop background changed to a ransom demand note", "Malware / Ransomware"),
    ("Computer infected with keylogger stealing my passwords", "Malware / Ransomware"),
    # phishing_social_engineering
    ("I received a fake PayPal email asking me to verify my account", "Phishing / Social Engineering"),
    ("Someone called pretending to be Microsoft support and asked for remote access", "Phishing / Social Engineering"),
    ("I clicked a link in an email and it looked like my bank but wasn't", "Phishing / Social Engineering"),
    ("Got an email from my boss asking for gift card numbers", "Phishing / Social Engineering"),
    ("Suspicious email asking me to reset my password urgently", "Phishing / Social Engineering"),
    ("I got a text message with a fake shipping notification link", "Phishing / Social Engineering"),
    ("An email pretending to be IRS said I owe taxes and need to pay now", "Phishing / Social Engineering"),
    ("Someone impersonated my CEO in an email and asked for a wire transfer", "Phishing / Social Engineering"),
    ("Fake login page stole my credentials when I clicked the link", "Phishing / Social Engineering"),
    ("I received a smishing text pretending to be my bank", "Phishing / Social Engineering"),
    ("Social engineering attack where someone tricked me into giving access", "Phishing / Social Engineering"),
    ("Email with attachment said I won a prize and asked for personal info", "Phishing / Social Engineering"),
    # financial_fraud
    ("There are transactions on my credit card I didn't make", "Financial Fraud"),
    ("Money was transferred out of my bank account without my permission", "Financial Fraud"),
    ("My credit card was charged for things I didn't buy", "Financial Fraud"),
    ("Someone made purchases using my debit card", "Financial Fraud"),
    ("Unauthorized wire transfer from my business account", "Financial Fraud"),
    ("My PayPal account sent money to someone I don't know", "Financial Fraud"),
    ("Fraudulent charges on my bank statement", "Financial Fraud"),
    ("Someone opened a credit card in my name", "Financial Fraud"),
    ("My bank account was drained overnight", "Financial Fraud"),
    ("Cryptocurrency stolen from my wallet", "Financial Fraud"),
    ("I was scammed out of money in an investment scheme", "Financial Fraud"),
    ("Fake check deposit fraud took money from my account", "Financial Fraud"),
    # data_breach_exposure
    ("I was notified that my data was exposed in a company breach", "Data Breach / Exposure"),
    ("My personal information appeared on the dark web", "Data Breach / Exposure"),
    ("I found my password in a leaked database online", "Data Breach / Exposure"),
    ("A company I use told me my data was stolen", "Data Breach / Exposure"),
    ("My customer database was exposed and dumped online", "Data Breach / Exposure"),
    ("I got a notification that my email and password were in a breach", "Data Breach / Exposure"),
    ("Sensitive files from our company are being sold online", "Data Breach / Exposure"),
    ("My medical records were exposed in a healthcare breach", "Data Breach / Exposure"),
    ("Employee data including SSNs was leaked in a breach", "Data Breach / Exposure"),
    ("Our database was accessed and data exfiltrated", "Data Breach / Exposure"),
    ("I found personal info about me posted on a hacker forum", "Data Breach / Exposure"),
    ("Data from our company appears on Pastebin", "Data Breach / Exposure"),
    # unauthorized_access
    ("An unknown person logged into our server and has admin access", "Unauthorized System Access"),
    ("My website was defaced by someone who got backend access", "Unauthorized System Access"),
    ("Suspicious admin account was created on our network", "Unauthorized System Access"),
    ("Someone has root access to our Linux server", "Unauthorized System Access"),
    ("I found an unauthorized SSH session on my server", "Unauthorized System Access"),
    ("Our internal systems were accessed from an outside IP", "Unauthorized System Access"),
    ("A hacker has backdoor access to our network", "Unauthorized System Access"),
    ("Unauthorized RDP access to our Windows Server was detected", "Unauthorized System Access"),
    ("Strange processes running on our server we didn't install", "Unauthorized System Access"),
    ("Our VPN logs show access from unauthorized users", "Unauthorized System Access"),
    ("Someone bypassed authentication on our web application", "Unauthorized System Access"),
    ("Privilege escalation detected in our cloud environment", "Unauthorized System Access"),
    # ddos
    ("Our website has been down for hours due to a flood of traffic", "DDoS / Service Disruption"),
    ("We are under a DDoS attack and our servers can't handle the load", "DDoS / Service Disruption"),
    ("Our service is being overwhelmed with fake requests", "DDoS / Service Disruption"),
    ("Our website is unreachable due to a massive traffic spike", "DDoS / Service Disruption"),
    ("We're experiencing a distributed denial of service attack", "DDoS / Service Disruption"),
    ("Our API is being bombarded with thousands of requests per second", "DDoS / Service Disruption"),
    ("Traffic from botnets is taking down our infrastructure", "DDoS / Service Disruption"),
    ("Our servers crashed due to a volumetric attack", "DDoS / Service Disruption"),
    # insider_threat
    ("I think an employee is stealing company data and sending it externally", "Insider Threat"),
    ("An employee was caught exfiltrating confidential files", "Insider Threat"),
    ("A disgruntled former employee may still have access to our systems", "Insider Threat"),
    ("I suspect someone on my team is leaking our source code", "Insider Threat"),
    ("An employee is suspected of selling our customer data", "Insider Threat"),
    ("Staff member was observed copying sensitive data to a USB drive", "Insider Threat"),
    ("Terminated employee accounts are still active and being used", "Insider Threat"),
    ("Someone inside the company is sabotaging our systems", "Insider Threat"),
]


def train_and_save_model():
    """Train TF-IDF + Logistic Regression pipeline and persist it to disk."""
    texts, labels = zip(*TRAINING_DATA)

    pipeline = Pipeline([
        ("tfidf", TfidfVectorizer(
            ngram_range=(1, 2),
            max_features=5000,
            sublinear_tf=True,
            stop_words="english",
        )),
        ("clf", LogisticRegression(
            max_iter=1000,
            C=5.0,
            solver="lbfgs",
            # multi_class="multinomial",
        )),
    ])

    pipeline.fit(texts, labels)
    joblib.dump(pipeline, MODEL_PATH)
    logger.info("✅ Triage model trained and saved to %s", MODEL_PATH)
    return pipeline


def load_or_train_model():
    """Load persisted model from disk, or train fresh if not found."""
    if MODEL_PATH.exists():
        try:
            model = joblib.load(MODEL_PATH)
            logger.info("✅ Triage model loaded from cache: %s", MODEL_PATH)
            return model
        except Exception as e:
            logger.warning("⚠️  Failed to load cached model (%s) — retraining.", e)
    return train_and_save_model()


# Load model at startup
TRIAGE_MODEL = load_or_train_model()


# ═════════════════════════════════════════════════════════════════════════════
#  SECTION 3 — WEBHOOK / IT ALERTING
# ═════════════════════════════════════════════════════════════════════════════

def trigger_it_alert(incident_label: str, severity: str, user_text: str, confidence: float):
    """
    Fire a JSON payload to the configured IT alert webhook (Slack/Discord/custom).
    Runs in a background thread so it never blocks the API response.
    """
    webhook_url = os.getenv("ALERT_WEBHOOK_URL", "")
    if not webhook_url or webhook_url.startswith("https://hooks.slack.com/services/YOUR"):
        logger.info("ℹ️  No valid ALERT_WEBHOOK_URL configured — skipping alert.")
        return

    timestamp = datetime.datetime.utcnow().isoformat() + "Z"
    truncated_text = (user_text[:300] + "…") if len(user_text) > 300 else user_text

    # Slack-compatible payload (also accepted by most webhook receivers)
    payload = {
        "text": f"🚨 *CYBER FIRST AID — CRITICAL INCIDENT DETECTED*",
        "attachments": [
            {
                "color": "#ef4444",
                "fields": [
                    {"title": "Incident Type", "value": incident_label, "short": True},
                    {"title": "Severity",       "value": severity,       "short": True},
                    {"title": "Confidence",     "value": f"{confidence:.1%}", "short": True},
                    {"title": "Timestamp",      "value": timestamp,      "short": True},
                    {"title": "User Statement", "value": truncated_text, "short": False},
                ],
                "footer": "Cyber First Aid Clinic — Enterprise Edition",
            }
        ],
    }

    # Generic JSON body for Discord/custom endpoints
    discord_payload = {
        "content": (
            f"🚨 **CRITICAL INCIDENT DETECTED**\n"
            f"**Type:** {incident_label}\n"
            f"**Severity:** {severity}\n"
            f"**Confidence:** {confidence:.1%}\n"
            f"**Time:** {timestamp}\n"
            f"**Statement:** {truncated_text}"
        )
    }

    def _send():
        for p in (payload, discord_payload):
            try:
                r = requests.post(webhook_url, json=p, timeout=5)
                if r.status_code in (200, 204):
                    logger.info("✅ IT alert webhook fired successfully.")
                    return
            except requests.RequestException as exc:
                logger.warning("⚠️  Webhook delivery attempt failed: %s", exc)
        logger.error("❌ All webhook delivery attempts failed.")

    threading.Thread(target=_send, daemon=True).start()


# ═════════════════════════════════════════════════════════════════════════════
#  SECTION 4 — GOOGLE GEMINI COMMUNICATOR
# ═════════════════════════════════════════════════════════════════════════════

def get_gemini_response(user_text: str, incident_label: str, steps: list[str]) -> str:
    """
    Use Google Gemini to generate a calming, empathetic communication
    that wraps the hardcoded steps WITHOUT inventing new instructions.
    """
    api_key = os.getenv("GEMINI_API_KEY", "")
    if not api_key or not GENAI_AVAILABLE:
        return (
            "AI communication layer unavailable (no API key configured). "
            "Please follow the hardcoded recovery steps listed below carefully and methodically. "
            "Take a breath — you are taking the right steps by seeking help immediately."
        )

    steps_text = "\n".join(f"  {i+1}. {s}" for i, s in enumerate(steps))

    prompt = f"""You are a calm, expert cybersecurity first-responder. A person is experiencing a cyber incident and is frightened.

INCIDENT TYPE (classified by our system): {incident_label}

USER'S DESCRIPTION:
"{user_text}"

MANDATORY RECOVERY STEPS (you MUST reference all of these — do not invent new technical steps):
{steps_text}

YOUR TASK:
Write a 3-4 paragraph response that:
1. Opens with calm, empathetic acknowledgment of what they're experiencing (1-2 sentences).
2. Reassures them that this is recoverable with the right steps.
3. Walks through the key recovery steps in plain, reassuring language (referencing the list above — do not skip or modify them).
4. Closes with a note about documenting everything and where to get further help.

CRITICAL RULES:
- Do NOT invent new technical steps not in the list above.
- Use a warm, professional tone — like a trusted expert friend.
- Keep technical jargon minimal and explain any terms you use.
- Do NOT mention you are an AI unless directly asked.
- Do NOT add disclaimers or caveats about AI limitations."""

    try:
        client = google_genai.Client(api_key=api_key)
        response = client.models.generate_content(
            model="gemini-2.0-flash",
            contents=prompt,
        )
        return response.text.strip()
    except Exception as e:
        logger.error("Gemini API error: %s", e)
        return (
            f"We understand this is a stressful situation. You've reached out at the right time — "
            f"this type of incident ({incident_label}) is recoverable if you act methodically. "
            f"Please work through the recovery steps below carefully. Document everything as you go, "
            f"including timestamps, screenshots, and any reference numbers from support teams."
        )


# ═════════════════════════════════════════════════════════════════════════════
#  SECTION 5 — OSINT MOCK (Breach Exposure Check)
# ═════════════════════════════════════════════════════════════════════════════

MOCK_BREACH_DB = {
    "test@example.com": [
        {"name": "MegaCorpLeaks2022", "date": "2022-08-14", "data_classes": ["Email", "Passwords", "Phone Numbers"], "description": "A major retail platform suffered a breach exposing 47M records."},
        {"name": "ForumDump2021", "date": "2021-03-01", "data_classes": ["Email", "Usernames", "IP Addresses"], "description": "An online forum database was exfiltrated and posted to a dark web marketplace."},
    ],
    "demo@company.org": [
        {"name": "LinkedInScrape2023", "date": "2023-05-20", "data_classes": ["Email", "Full Names", "Job Titles", "LinkedIn URLs"], "description": "Mass scraping of professional profile data exposed in a public dataset."},
    ],
}

def mock_osint_lookup(email: str) -> dict:
    """Return simulated breach data for a given email address."""
    email_lower = email.lower().strip()

    # Return known mock entries if email matches
    if email_lower in MOCK_BREACH_DB:
        breaches = MOCK_BREACH_DB[email_lower]
    else:
        # Deterministically generate 0-2 fake breaches based on email hash
        h = sum(ord(c) for c in email_lower)
        if h % 3 == 0:
            breaches = []
        elif h % 3 == 1:
            breaches = [
                {
                    "name": "DataBrokerExpose2023",
                    "date": "2023-11-02",
                    "data_classes": ["Email", "Full Names", "Physical Addresses"],
                    "description": "Data broker aggregation site exposed personal records for millions of individuals.",
                }
            ]
        else:
            breaches = [
                {
                    "name": "EcommerceHack2022",
                    "date": "2022-06-18",
                    "data_classes": ["Email", "Passwords (bcrypt)", "Billing Addresses"],
                    "description": "An e-commerce platform was compromised; hashed passwords and billing info leaked.",
                },
                {
                    "name": "MobileAppLeak2023",
                    "date": "2023-09-05",
                    "data_classes": ["Email", "Phone Numbers", "Device IDs"],
                    "description": "A misconfigured cloud bucket exposed app user data for 3 months before discovery.",
                },
            ]

    return {
        "email": email,
        "breach_count": len(breaches),
        "breaches": breaches,
        "checked_at": datetime.datetime.utcnow().isoformat() + "Z",
        "disclaimer": (
            "⚠️  THIS IS A SIMULATED MOCK RESPONSE for demonstration purposes only. "
            "For real breach data, use Have I Been Pwned (https://haveibeenpwned.com)."
        ),
    }


# ═════════════════════════════════════════════════════════════════════════════
#  SECTION 6 — PDF REPORT GENERATOR
# ═════════════════════════════════════════════════════════════════════════════

class IncidentReportPDF(FPDF):
    def header(self):
        self.set_fill_color(15, 23, 42)          # dark background
        self.rect(0, 0, 210, 297, "F")           # fill page
        self.set_fill_color(239, 68, 68)         # red accent bar
        self.rect(0, 0, 210, 3, "F")
        self.set_font("Helvetica", "B", 16)
        self.set_text_color(239, 68, 68)
        self.set_y(10)
        self.cell(0, 10, "CYBER FIRST AID CLINIC — INCIDENT REPORT", align="C", new_x="LMARGIN", new_y="NEXT")
        self.set_font("Helvetica", "", 8)
        self.set_text_color(148, 163, 184)
        self.cell(0, 5, "ENTERPRISE EDITION  |  AUTOMATED TIER-1 SOC", align="C", new_x="LMARGIN", new_y="NEXT")
        self.ln(4)

    def footer(self):
        self.set_y(-15)
        self.set_font("Helvetica", "I", 8)
        self.set_text_color(100, 116, 139)
        self.cell(0, 10, f"CONFIDENTIAL — Page {self.page_no()} | Generated {datetime.datetime.utcnow().strftime('%Y-%m-%d %H:%M:%S')} UTC", align="C")

    def section_title(self, title: str):
        self.set_fill_color(30, 41, 59)
        self.set_text_color(239, 68, 68)
        self.set_font("Helvetica", "B", 11)
        self.cell(0, 8, f"  {title}", fill=True, new_x="LMARGIN", new_y="NEXT")
        self.ln(2)

    def body_text(self, text: str, color=(203, 213, 225)):
        self.set_font("Helvetica", "", 10)
        self.set_text_color(*color)
        self.multi_cell(0, 6, text)
        self.ln(2)

    def key_value(self, key: str, value: str, value_color=(248, 250, 252)):
        self.set_font("Helvetica", "B", 10)
        self.set_text_color(148, 163, 184)
        self.cell(55, 7, key + ":", new_x="RIGHT", new_y="TOP")
        self.set_font("Helvetica", "", 10)
        self.set_text_color(*value_color)
        self.multi_cell(0, 7, value)

    def numbered_step(self, number: int, text: str):
        self.set_font("Helvetica", "B", 10)
        self.set_text_color(239, 68, 68)
        self.cell(10, 6, f"{number}.", new_x="RIGHT", new_y="TOP")
        self.set_font("Helvetica", "", 10)
        self.set_text_color(203, 213, 225)
        self.multi_cell(0, 6, text)
        self.ln(1)


def generate_pdf_report(
    incident_label: str,
    severity: str,
    confidence: float,
    user_text: str,
    steps: list[str],
    ai_response: str,
    report_id: str,
) -> bytes:
    """Generate a complete PDF incident report and return as bytes."""
    pdf = IncidentReportPDF(orientation="P", unit="mm", format="A4")
    pdf.set_auto_page_break(auto=True, margin=20)
    pdf.add_page()

    # ── Report Metadata ──────────────────────────────────────────
    pdf.section_title("REPORT METADATA")
    pdf.key_value("Report ID",     report_id)
    pdf.key_value("Generated At",  datetime.datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S UTC"))
    pdf.key_value("Classification","CONFIDENTIAL — HANDLE WITH CARE")
    pdf.ln(4)

    # ── Incident Classification ───────────────────────────────────
    pdf.section_title("INCIDENT CLASSIFICATION")
    sev_color = (239, 68, 68) if severity == "CRITICAL" else (249, 115, 22) if severity == "HIGH" else (234, 179, 8)
    pdf.key_value("Incident Type",  incident_label)
    pdf.key_value("Severity Level", severity, value_color=sev_color)
    pdf.key_value("ML Confidence",  f"{confidence:.1%}  (TF-IDF + Logistic Regression)")
    pdf.ln(4)

    # ── User Statement ────────────────────────────────────────────
    pdf.section_title("USER INCIDENT STATEMENT")
    pdf.body_text(user_text)
    pdf.ln(2)

    # ── AI Guidance ───────────────────────────────────────────────
    pdf.section_title("AI-ASSISTED GUIDANCE (Gemini)")
    pdf.body_text(ai_response if ai_response else "AI guidance unavailable.")
    pdf.ln(2)

    # ── Recovery Steps ────────────────────────────────────────────
    pdf.section_title("HARDCODED RECOVERY PROTOCOL")
    pdf.body_text("The following steps are deterministically assigned and verified. Follow them in order.", color=(148, 163, 184))
    pdf.ln(2)
    for i, step in enumerate(steps, 1):
        pdf.numbered_step(i, step)
    pdf.ln(4)

    # ── Legal Footer ─────────────────────────────────────────────
    pdf.section_title("LEGAL & DISCLAIMER")
    pdf.body_text(
        "This report was generated automatically by Cyber First Aid Clinic — Enterprise Edition. "
        "It is intended for informational and immediate incident response guidance only. "
        "It does not constitute legal, professional cybersecurity, or law enforcement advice. "
        "Retain this document for insurance claims, law enforcement reports, and post-incident review. "
        "Consult a qualified cybersecurity professional for forensic investigation and remediation.",
        color=(100, 116, 139),
    )

    return bytes(pdf.output())


# ═════════════════════════════════════════════════════════════════════════════
#  SECTION 7 — FLASK ROUTES
# ═════════════════════════════════════════════════════════════════════════════

@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/triage", methods=["POST"])
def triage():
    """
    Main triage endpoint.
    1. Classify incident with scikit-learn
    2. Retrieve hardcoded protocol
    3. Fire IT alert webhook if critical
    4. Call Gemini for empathetic communication
    5. Return full response JSON
    """
    data = request.get_json(silent=True) or {}
    user_text = (data.get("text") or "").strip()

    if not user_text:
        return jsonify({"error": "No incident description provided."}), 400
    if len(user_text) > 4000:
        return jsonify({"error": "Description too long (max 4000 characters)."}), 400

    # ── ML Classification ─────────────────────────────────────────
    proba = TRIAGE_MODEL.predict_proba([user_text])[0]
    classes = TRIAGE_MODEL.classes_
    top_idx = int(np.argmax(proba))
    predicted_label = classes[top_idx]
    confidence = float(proba[top_idx])

    # Map label → protocol key
    protocol_key = LABEL_TO_PROTOCOL.get(predicted_label)
    if not protocol_key:
        # Fallback
        protocol_key = "phishing_social_engineering"

    protocol = INCIDENT_PROTOCOLS[protocol_key]

    # ── Confidence breakdown (top 3) ──────────────────────────────
    sorted_idx = np.argsort(proba)[::-1][:3]
    top_predictions = [
        {"label": classes[int(i)], "confidence": float(proba[int(i)])}
        for i in sorted_idx
    ]

    # ── Webhook Alert ─────────────────────────────────────────────
    alert_fired = False
    if protocol["critical"]:
        trigger_it_alert(protocol["label"], protocol["severity"], user_text, confidence)
        alert_fired = True

    # ── Gemini Response ───────────────────────────────────────────
    ai_response = get_gemini_response(user_text, protocol["label"], protocol["steps"])

    return jsonify({
        "incident_label":    protocol["label"],
        "protocol_key":      protocol_key,
        "severity":          protocol["severity"],
        "severity_color":    protocol["color"],
        "confidence":        confidence,
        "top_predictions":   top_predictions,
        "steps":             protocol["steps"],
        "ai_response":       ai_response,
        "alert_fired":       alert_fired,
        "critical":          protocol["critical"],
        "analyzed_at":       datetime.datetime.utcnow().isoformat() + "Z",
    })


@app.route("/api/osint", methods=["POST"])
def osint():
    """
    Mock OSINT breach-exposure check for a given email address.
    """
    data = request.get_json(silent=True) or {}
    email = (data.get("email") or "").strip()

    if not email:
        return jsonify({"error": "No email address provided."}), 400
    if "@" not in email or "." not in email.split("@")[-1]:
        return jsonify({"error": "Invalid email address format."}), 400

    result = mock_osint_lookup(email)
    return jsonify(result)


@app.route("/api/report", methods=["POST"])
def report():
    """
    Generate and return a downloadable PDF incident report.
    """
    data = request.get_json(silent=True) or {}

    required = ["incident_label", "severity", "confidence", "user_text", "steps"]
    for field in required:
        if field not in data:
            return jsonify({"error": f"Missing required field: {field}"}), 400

    import uuid
    report_id = f"CFA-{datetime.datetime.utcnow().strftime('%Y%m%d')}-{str(uuid.uuid4()).upper()[:8]}"

    try:
        pdf_bytes = generate_pdf_report(
            incident_label=data["incident_label"],
            severity=data["severity"],
            confidence=float(data["confidence"]),
            user_text=data["user_text"],
            steps=data["steps"],
            ai_response=data.get("ai_response", ""),
            report_id=report_id,
        )
    except Exception as e:
        logger.error("PDF generation error: %s", e)
        return jsonify({"error": f"PDF generation failed: {str(e)}"}), 500

    filename = f"incident_report_{report_id}.pdf"
    return send_file(
        io.BytesIO(pdf_bytes),
        mimetype="application/pdf",
        as_attachment=True,
        download_name=filename,
    )


@app.route("/api/health", methods=["GET"])
def health():
    """Health check endpoint."""
    return jsonify({
        "status": "operational",
        "model_loaded": TRIAGE_MODEL is not None,
        "gemini_configured": bool(os.getenv("GEMINI_API_KEY")),
        "webhook_configured": bool(os.getenv("ALERT_WEBHOOK_URL")),
        "incident_protocols": len(INCIDENT_PROTOCOLS),
        "training_samples": len(TRAINING_DATA),
        "timestamp": datetime.datetime.utcnow().isoformat() + "Z",
    })


# ═════════════════════════════════════════════════════════════════════════════
#  SECTION 8 — ENTRYPOINT
# ═════════════════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    port = int(os.getenv("PORT", 5000))
    debug = os.getenv("FLASK_DEBUG", "0") == "1"
    logger.info("🚀 Cyber First Aid Clinic starting on http://127.0.0.1:%d", port)
    app.run(host="0.0.0.0", port=port, debug=debug)