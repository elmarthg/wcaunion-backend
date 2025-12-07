import os
import logging
from datetime import datetime

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, EmailStr

from googleapiclient.discovery import build
from google.oauth2 import service_account

# --------------------------------------------------------------------
# Logging
# --------------------------------------------------------------------
logger = logging.getLogger("app")
logging.basicConfig(level=logging.INFO)

# --------------------------------------------------------------------
# FastAPI app + CORS
# --------------------------------------------------------------------
app = FastAPI(
    title="Weingart Workers Union Backend",
    description="API for contact and get-involved forms (Google Sheets only).",
)

origins = [
    "http://localhost:5500",
    "http://127.0.0.1:5500",
    "https://wcaunion.org",
    "https://www.wcaunion.org",
    # Add your deployed frontend URL later (e.g. Netlify):
    # "https://your-site-name.netlify.app",
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

# --------------------------------------------------------------------
# Google Sheets config
# --------------------------------------------------------------------
SCOPES = ["https://www.googleapis.com/auth/spreadsheets"]
GOOGLE_SHEET_ID = os.getenv("GOOGLE_SHEET_ID")
# Defaults to file in project root: google-service-account.json
SERVICE_ACCOUNT_FILE = os.getenv("GOOGLE_SERVICE_ACCOUNT_FILE", "google-service-account.json")

SHEETS_CREDS = None
if GOOGLE_SHEET_ID and os.path.exists(SERVICE_ACCOUNT_FILE):
    try:
        SHEETS_CREDS = service_account.Credentials.from_service_account_file(
            SERVICE_ACCOUNT_FILE,
            scopes=SCOPES,
        )
        logger.info("Google Sheets credentials loaded from %s", SERVICE_ACCOUNT_FILE)
    except Exception as exc:
        logger.error("Failed to load Google service account credentials: %s", exc)
else:
    if not GOOGLE_SHEET_ID:
        logger.warning("GOOGLE_SHEET_ID not set; Google Sheets logging disabled.")
    if not os.path.exists(SERVICE_ACCOUNT_FILE):
        logger.warning("Service account file %s not found; Google Sheets logging disabled.", SERVICE_ACCOUNT_FILE)


def append_to_sheet(range_name: str, values: list):
    """Append a single row to the given sheet range (tab)."""
    if not (SHEETS_CREDS and GOOGLE_SHEET_ID):
        logger.warning("Sheets not configured; skipping append for %s", range_name)
        return

    logger.info("append_to_sheet called for %s", range_name)

    try:
        service = build("sheets", "v4", credentials=SHEETS_CREDS)
        body = {"values": [values]}
        service.spreadsheets().values().append(
            spreadsheetId=GOOGLE_SHEET_ID,
            range=range_name,
            valueInputOption="USER_ENTERED",
            insertDataOption="INSERT_ROWS",
            body=body,
        ).execute()
        logger.info("Appended row to sheet range %s", range_name)
    except Exception as exc:
        logger.error("Failed to append to Google Sheet (%s): %s", range_name, exc)


# --------------------------------------------------------------------
# Pydantic models (request/response)
# --------------------------------------------------------------------
class ContactIn(BaseModel):
    name: str
    email: EmailStr
    role: str | None = None
    program: str | None = None
    message: str


class ContactOut(BaseModel):
    message: str


class GetInvolvedIn(BaseModel):
    name: str
    email: EmailStr
    phone: str | None = None
    role: str | None = None
    program: str | None = None
    interest: str | None = None
    concerns: str | None = None


class GetInvolvedOut(BaseModel):
    message: str


# --------------------------------------------------------------------
# Routes (Sheets only)
# --------------------------------------------------------------------
@app.post("/api/contact", response_model=ContactOut)
def create_contact_submission(payload: ContactIn):
    if not payload.message.strip():
        raise HTTPException(status_code=400, detail="Message is required")

    # Google Sheet: Contact tab
    try:
        append_to_sheet(
            "Contact!A:F",  # tab name Contact, columns A-F
            [
                datetime.utcnow().isoformat(),
                payload.name.strip(),
                payload.email.strip(),
                (payload.role or "").strip(),
                (payload.program or "").strip(),
                payload.message.strip(),
            ],
        )
    except Exception as exc:
        logger.error("Failed to append contact submission to sheet: %s", exc)

    return ContactOut(
        message="Thanks for reaching out. An organizer will follow up."
    )


@app.post("/api/get-involved", response_model=GetInvolvedOut)
def create_get_involved(payload: GetInvolvedIn):
    # Google Sheet: GetInvolved tab
    try:
        append_to_sheet(
            "GetInvolved!A:H",   # tab name GetInvolved, columns A-H
            [
                datetime.utcnow().isoformat(),
                payload.name.strip(),
                payload.email.strip(),
                (payload.phone or "").strip(),
                (payload.role or "").strip(),
                (payload.program or "").strip(),
                (payload.interest or "").strip(),
                (payload.concerns or "").strip(),
            ],
        )
    except Exception as exc:
        logger.error("Failed to append get involved submission to sheet: %s", exc)

    return GetInvolvedOut(
        message="Thanks for stepping up. An organizer will connect with you soon."
    )


@app.get("/health")
def health_check():
    return {"status": "ok"}


@app.get("/debug/config")
def debug_config():
    """Small helper to see if Sheets config is wired correctly."""
    return {
        "have_google_sheet_id": bool(GOOGLE_SHEET_ID),
        "service_account_file": SERVICE_ACCOUNT_FILE,
        "service_account_file_exists": os.path.exists(SERVICE_ACCOUNT_FILE),
        "have_sheets_creds": SHEETS_CREDS is not None,
    }
