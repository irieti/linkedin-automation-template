"""Publish one due LinkedIn post from a Google Sheets queue."""
import argparse
import base64
from contextlib import ExitStack
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
from urllib.parse import urlsplit

from google.auth.exceptions import GoogleAuthError
from google.auth.transport.requests import AuthorizedSession
from google.oauth2.service_account import Credentials
import requests

COLUMNS = (
    "id", "publish_at", "text", "image_prompt", "alt_text", "status", "linkedin_urn"
)
SCOPE = "https://www.googleapis.com/auth/spreadsheets"
LINKEDIN = "https://api.linkedin.com/rest"
ROOT = Path(__file__).resolve().parent


class PublisherError(Exception):
    """An error message safe to print in a CI log."""


def setting(name):
    value = os.getenv(name, "").strip()
    if not value:
        raise PublisherError(f"Missing configuration: {name}.")
    return value


def require_status(response, allowed, operation):
    if response.status_code not in allowed:
        raise PublisherError(f"{operation}: HTTP {response.status_code}")


def select_post(rows, now, allow_draft):
    if not rows or tuple(rows[0]) != COLUMNS:
        raise PublisherError("Queue headings must match the README.")
    due = []
    seen = set()
    for number, values in enumerate(rows[1:], start=2):
        if not any(values):
            continue
        post = dict(zip(COLUMNS, (values + [""] * len(COLUMNS))[:len(COLUMNS)]))
        post_id = post["id"]
        if not isinstance(post_id, str) or not re.fullmatch(r"[A-Za-z0-9_-]+", post_id):
            raise PublisherError(f"Invalid ID in row {number}.")
        if post_id in seen:
            raise PublisherError(f"Duplicate queue ID in row {number}.")
        seen.add(post_id)
        eligible = ("READY", "DRAFT") if allow_draft else ("READY",)
        if post["status"] not in eligible:
            continue
        if post["linkedin_urn"]:
            raise PublisherError(f"Row {number} already has a LinkedIn URN.")
        try:
            timestamp = datetime.fromisoformat(post["publish_at"])
        except (ValueError, TypeError):
            raise PublisherError(f"Row {number} needs a plain-text ISO 8601 timestamp.") from None
        if timestamp.tzinfo is None:
            raise PublisherError(f"Missing UTC offset in row {number}.")
        if timestamp <= now or allow_draft:
            due.append((timestamp, number, post))
    return min(due, default=None, key=lambda item: item[:2])


def make_image(post):
    references = sorted((ROOT / "brand/references").glob("*.png"))
    if not references:
        raise PublisherError("Add at least one PNG to brand/references.")
    style = (ROOT / "brand/style.md").read_text(encoding="utf-8")
    prompt = f"Brand rules:\n{style}\n\nImage brief:\n{post['image_prompt']}"
    with ExitStack() as files:
        images = [
            ("image[]", (path.name, files.enter_context(path.open("rb")), "image/png"))
            for path in references[:4]
        ]
        result = requests.post(
            "https://api.openai.com/v1/images/edits",
            headers={"Authorization": "Bearer " + setting("OPENAI_API_KEY")},
            data={"model": setting("OPENAI_IMAGE_MODEL"), "prompt": prompt,
                  "size": "auto", "output_format": "png", "n": 1},
            files=images,
            timeout=(10, 240),
        )
    require_status(result, {200}, "Image generation")
    return base64.b64decode(result.json()["data"][0]["b64_json"], validate=True)


def media_payload(image, alt, author, headers):
    initialized = requests.post(
        f"{LINKEDIN}/images",
        params={"action": "initializeUpload"},
        json={"initializeUploadRequest": {"owner": author}},
        headers=headers, timeout=30, allow_redirects=False,
    )
    require_status(initialized, {200, 201}, "LinkedIn initializeUpload")
    value = initialized.json()["value"]
    target = urlsplit(value["uploadUrl"])
    if target.scheme != "https" or not target.hostname or not (
        target.hostname == "linkedin.com" or target.hostname.endswith(".linkedin.com")
    ) or target.username or target.password:
        raise PublisherError("Unexpected LinkedIn upload host.")
    uploaded = requests.put(
        value["uploadUrl"], data=image,
        headers={"Authorization": headers["Authorization"], "Content-Type": "image/png"},
        timeout=90, allow_redirects=False,
    )
    require_status(uploaded, {200, 201, 204}, "LinkedIn image upload")
    return {"media": {"id": value["image"], "altText": alt}}


def run(mode):
    account = json.loads(setting("GOOGLE_SERVICE_ACCOUNT_JSON"))
    credentials = Credentials.from_service_account_info(account, scopes=[SCOPE])
    sheet_id = setting("GOOGLE_SHEET_ID")
    if not re.fullmatch(r"[A-Za-z0-9_-]+", sheet_id):
        raise PublisherError("Invalid spreadsheet ID.")
    base = f"https://sheets.googleapis.com/v4/spreadsheets/{sheet_id}/values"
    with AuthorizedSession(credentials) as sheets:
        response = sheets.get(
            f"{base}/Queue!A:G", params={"valueRenderOption": "UNFORMATTED_VALUE"}, timeout=30
        )
        require_status(response, {200}, "Read queue")
        selected = select_post(response.json().get("values", []), datetime.now(timezone.utc), mode != "publish")
        if selected is None:
            print("No eligible posts.")
            return
        _, row, post = selected
        text, image_prompt, alt_text = (post[key] for key in ("text", "image_prompt", "alt_text"))
        if not isinstance(text, str) or not text.strip() or len(text) > 3000:
            raise PublisherError(f"Row {row} needs post text of 1 to 3000 characters.")
        if not isinstance(image_prompt, str) or not isinstance(alt_text, str):
            raise PublisherError(f"Image fields in row {row} must be plain text.")
        has_image = bool(image_prompt.strip())
        if has_image and not alt_text.strip():
            raise PublisherError(f"Row {row} needs alt_text when image_prompt is filled.")

        if mode != "publish":
            print(f"Checked row {row}: {len(text)} characters, image requested: {has_image}.")
            if mode == "preview":
                if not has_image:
                    raise PublisherError(f"Row {row} is a text-only post.")
                Path("preview.png").write_bytes(make_image(post))
                print("Image preview saved. No LinkedIn request was sent.")
            return

        author = setting("LINKEDIN_AUTHOR_URN")
        if not re.fullmatch(r"urn:li:person:[A-Za-z0-9_-]+", author):
            raise PublisherError("Expected a LinkedIn personal-profile URN.")
        version = os.getenv("LINKEDIN_VERSION", "").strip() or "202611"
        if not re.fullmatch(r"20[0-9]{2}(0[1-9]|1[0-2])", version):
            raise PublisherError("LINKEDIN_VERSION must use YYYYMM format.")
        headers = {
            "Authorization": "Bearer " + setting("LINKEDIN_ACCESS_TOKEN"),
            "Linkedin-Version": version,
            "X-Restli-Protocol-Version": "2.0.0",
        }
        payload = {
            "author": author, "commentary": text, "visibility": "PUBLIC",
            "distribution": {"feedDistribution": "MAIN_FEED", "targetEntities": [],
                             "thirdPartyDistributionChannels": []},
            "lifecycleState": "PUBLISHED", "isReshareDisabledByAuthor": False,
        }
        if has_image:
            payload["content"] = media_payload(make_image(post), alt_text, author, headers)

        def require_same_row(status):
            current = sheets.get(
                f"{base}/Queue!A{row}:G{row}",
                params={"valueRenderOption": "UNFORMATTED_VALUE"}, timeout=30,
            )
            require_status(current, {200}, "Recheck queue row")
            expected = [post[key] for key in COLUMNS]
            expected[5] = status
            rows = current.json().get("values") or [[]]
            actual = rows[0] + [""] * (len(COLUMNS) - len(rows[0]))
            if actual != expected:
                raise PublisherError(f"Row {row} changed. Inspect the queue before retrying.")

        def set_status(status, urn=""):
            updated = sheets.put(
                f"{base}/Queue!F{row}:G{row}", params={"valueInputOption": "RAW"},
                json={"values": [[status, urn]]}, timeout=30,
            )
            require_status(updated, {200}, f"Set {status}")

        # A crash or ambiguous response leaves SENDING. Resolve it before retrying.
        require_same_row("READY")
        set_status("SENDING")
        result = requests.post(
            f"{LINKEDIN}/posts", headers=headers, timeout=45,
            allow_redirects=False,
            json=payload,
        )
        if result.status_code in {400, 401, 403, 404, 422, 429}:
            require_same_row("SENDING")
            set_status("FAILED")
        require_status(result, {201}, "LinkedIn create post")
        urn = result.headers.get("x-restli-id", "")
        if not urn:
            raise PublisherError("LinkedIn returned 201 without a post ID. Inspect the profile.")
        require_same_row("SENDING")
        set_status("PUBLISHED", urn)
        print(f"Published queue row {row}.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    options = parser.add_mutually_exclusive_group(required=True)
    options.add_argument("--check", dest="mode", action="store_const", const="check")
    options.add_argument("--preview", dest="mode", action="store_const", const="preview")
    options.add_argument("--publish", dest="mode", action="store_const", const="publish")
    args = parser.parse_args()
    try:
        run(args.mode)
    except PublisherError as exc:
        parser.exit(1, f"{exc}\n")
    except requests.RequestException as exc:
        # The full exception can contain an upload URL with credentials.
        parser.exit(1, f"Network failure ({type(exc).__name__}). Check the queue before retrying.\n")
    except (OSError, GoogleAuthError, ValueError, KeyError, TypeError) as exc:
        parser.exit(1, f"Publication workflow failed ({type(exc).__name__}). Check the queue and settings.\n")
