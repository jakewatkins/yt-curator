"""Google OAuth: one-time consent flow and unattended credential refresh."""

import logging

from google.auth.exceptions import RefreshError
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials

SCOPES = ["https://www.googleapis.com/auth/youtube"]
TOKEN_URI = "https://oauth2.googleapis.com/token"

log = logging.getLogger(__name__)


class AuthError(Exception):
    pass


def run_consent_flow(client_id: str, client_secret: str, store) -> None:
    """Interactive: open the browser, get consent, and save the refresh token."""
    from google_auth_oauthlib.flow import InstalledAppFlow

    flow = InstalledAppFlow.from_client_config(
        {
            "installed": {
                "client_id": client_id,
                "client_secret": client_secret,
                "auth_uri": "https://accounts.google.com/o/oauth2/auth",
                "token_uri": TOKEN_URI,
                "redirect_uris": ["http://localhost"],
            }
        },
        SCOPES,
    )
    # prompt=consent ensures Google issues a refresh token even on re-auth.
    creds = flow.run_local_server(port=0, prompt="consent", access_type="offline")
    if not creds.refresh_token:
        raise AuthError("Google did not return a refresh token")
    store.save({"refresh_token": creds.refresh_token, "scopes": SCOPES})


def load_credentials(client_id: str, client_secret: str, store) -> Credentials:
    """Non-interactive: build credentials from the stored refresh token and refresh them."""
    token = store.load()
    if not token or not token.get("refresh_token"):
        raise AuthError(f"no refresh token in {store.describe()}; run `yt-curator auth` first")

    creds = Credentials(
        token=None,
        refresh_token=token["refresh_token"],
        token_uri=TOKEN_URI,
        client_id=client_id,
        client_secret=client_secret,
        scopes=token.get("scopes", SCOPES),
    )
    try:
        creds.refresh(Request())
    except RefreshError as e:
        raise AuthError(
            f"refresh token rejected ({e}); run `yt-curator auth` again. "
            "If this happens weekly, set the Google OAuth app to 'In production'."
        )

    if creds.refresh_token and creds.refresh_token != token["refresh_token"]:
        log.info("Google rotated the refresh token; saving the new one")
        store.save({"refresh_token": creds.refresh_token, "scopes": token.get("scopes", SCOPES)})
    return creds
