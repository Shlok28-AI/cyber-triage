# Cyber Triage — Enterprise Edition

An automated Tier-1 Security Operations Center (SOC) web application built with **Flask** to help individuals and small businesses triage and respond to cybersecurity incidents. It pairs a scikit-learn text classifier with deterministic recovery playbooks, Google Gemini guidance, optional webhook alerts, a simulated email breach check, and downloadable PDF incident reports.

## Features

* **ML Incident Triage (`POST /api/triage`):** Uses a scikit-learn `TfidfVectorizer` + `LogisticRegression` pipeline to classify incident descriptions across eight categories:
  * Account Takeover (`HIGH`)
  * Malware / Ransomware (`CRITICAL`)
  * Phishing / Social Engineering (`MEDIUM`)
  * Financial Fraud (`CRITICAL`)
  * Data Breach / Exposure (`HIGH`)
  * Unauthorized System Access (`CRITICAL`)
  * DDoS / Service Disruption (`HIGH`)
  * Insider Threat (`HIGH`)
* **Deterministic Recovery Playbooks:** Maps each classified incident to hardcoded, step-by-step response actions so core guidance remains consistent.
* **AI Incident Advisor:** Uses Google Gemini (`google-genai`) to present the mandatory recovery steps in calm, plain language tailored to the user's description.
* **Webhook Alerting:** Sends background JSON alerts to a configured webhook URL (Slack, Discord, or custom endpoint) for critical incidents.
* **Email Breach Scan (`POST /api/osint`):** Simulated breach-exposure lookup for demonstration purposes (clearly labeled as mock data).
* **PDF Incident Reports (`POST /api/report`):** Generates downloadable A4 PDF reports via `fpdf2` containing metadata, classification details, user statement, AI guidance, recovery steps, and a disclaimer.
* **Health Check (`GET /api/health`):** Returns operational status and environment configuration flags.

## Project Structure

```text
cyber-triage/
├── app.py                  # Main Flask application, ML pipeline, Gemini, webhooks, OSINT mock & PDF generator
├── templates/
│   └── index.html          # Web UI
├── model/                  # Persisted trained model (auto-created on run if missing)
├── .env.example            # Environment variable template
├── .gitignore              # Git ignore rules
└── requirements.txt        # Python dependencies
