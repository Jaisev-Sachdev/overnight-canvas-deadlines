#!/usr/bin/env python3
"""Canvas Deadline Monitor for NUS LMS."""
from __future__ import annotations

import logging
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import NamedTuple

import requests
from canvasapi import Canvas
from canvasapi.exceptions import CanvasException
from dotenv import load_dotenv

BASE_DIR = Path(__file__).parent
LOG_DIR = BASE_DIR / "logs"
LOG_DIR.mkdir(exist_ok=True)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler(LOG_DIR / "cron.log"),
    ],
)
log = logging.getLogger(__name__)

load_dotenv(BASE_DIR / ".env")

CANVAS_API_URL: str = os.environ.get("CANVAS_API_URL", "https://canvas.nus.edu.sg")
CANVAS_API_KEY: str = os.environ.get("CANVAS_API_KEY", "")
TELEGRAM_BOT_TOKEN: str = os.environ.get("TELEGRAM_BOT_TOKEN", "")
TELEGRAM_CHAT_ID: str = os.environ.get("TELEGRAM_CHAT_ID", "")
WARNING_DAYS: int = int(os.environ.get("WARNING_DAYS", "7"))

SGT = timezone(timedelta(hours=8))


class Assignment(NamedTuple):
    course_name: str
    name: str
    due_at: datetime
    urgency: str


def classify_urgency(due: datetime, now: datetime) -> str:
    delta = due - now
    hours = delta.total_seconds() / 3600
    if hours < 0:
        return "overdue"
    if hours <= 24:
        return "today"
    if hours <= 48:
        return "tomorrow"
    if hours <= 168:
        return "week"
    return "later"


def fetch_assignments() -> list[Assignment]:
    if not CANVAS_API_KEY:
        raise ValueError("CANVAS_API_KEY is not set in .env")

    log.info("Connecting to Canvas at %s", CANVAS_API_URL)
    canvas = Canvas(CANVAS_API_URL, CANVAS_API_KEY)

    try:
        user = canvas.get_current_user()
        log.info("Authenticated as: %s", user.name)
    except CanvasException as e:
        raise RuntimeError(f"Canvas authentication failed: {e}") from e

    now_sgt = datetime.now(SGT)
    cutoff = now_sgt + timedelta(days=WARNING_DAYS)
    results: list[Assignment] = []

    try:
        courses = list(user.get_courses(enrollment_state="active"))
    except CanvasException as e:
        raise RuntimeError(f"Failed to fetch courses: {e}") from e

    log.info("Found %d active course(s)", len(courses))

    for course in courses:
        course_name = getattr(course, "name", f"Course {course.id}")
        log.info("  Processing: %s", course_name)

        try:
            assignments = list(course.get_assignments(bucket="upcoming"))
        except CanvasException as e:
            log.warning("  Could not fetch assignments for %s: %s", course_name, e)
            continue

        for asgn in assignments:
            if not getattr(asgn, "due_at", None):
                continue
            try:
                due_utc = datetime.fromisoformat(asgn.due_at.replace("Z", "+00:00"))
            except (ValueError, AttributeError):
                continue

            due_sgt = due_utc.astimezone(SGT)
            if due_sgt > cutoff:
                continue

            try:
                submission = asgn.get_submission(user.id)
                workflow = getattr(submission, "workflow_state", "unsubmitted")
                submitted_at = getattr(submission, "submitted_at", None)
            except CanvasException:
                workflow = "unsubmitted"
                submitted_at = None

            if workflow in ("submitted", "graded") or submitted_at:
                log.info("    [SKIP] %s (already submitted)", asgn.name)
                continue

            urgency = classify_urgency(due_sgt, now_sgt)
            results.append(Assignment(
                course_name=course_name,
                name=asgn.name,
                due_at=due_sgt,
                urgency=urgency,
            ))
            log.info("    [%s] %s — due %s", urgency.upper(), asgn.name,
                     due_sgt.strftime("%a %d %b %H:%M"))

    return results


def escape_md(text: str) -> str:
    """Escape MarkdownV2 special characters."""
    special = r"_*[]()~`>#+-=|{}.!"
    for ch in special:
        text = text.replace(ch, f"\\{ch}")
    return text


def format_message(assignments: list[Assignment]) -> str:
    now_sgt = datetime.now(SGT)
    date_str = now_sgt.strftime("%A, %b %-d")

    lines = [f"📚 *Canvas Deadline Brief* — {escape_md(date_str)}\n"]

    groups: dict[str, list[Assignment]] = {
        "overdue": [], "today": [], "tomorrow": [], "week": [], "later": [],
    }
    for a in assignments:
        groups[a.urgency].append(a)

    has_content = False

    def day_str(a: Assignment) -> str:
        return escape_md(a.due_at.strftime("%a %d %b %H:%M"))

    def time_str(a: Assignment) -> str:
        return escape_md(a.due_at.strftime("%H:%M"))

    if groups["overdue"]:
        has_content = True
        lines.append("🔴 *OVERDUE — Submit Now\\!*")
        for a in sorted(groups["overdue"], key=lambda x: x.due_at):
            lines.append(f"• {escape_md(a.course_name)}: {escape_md(a.name)} — was due {day_str(a)}")
        lines.append("")

    if groups["today"]:
        has_content = True
        lines.append("🔴 *Due Today*")
        for a in sorted(groups["today"], key=lambda x: x.due_at):
            lines.append(f"• {escape_md(a.course_name)}: {escape_md(a.name)} — {time_str(a)}")
        lines.append("")

    if groups["tomorrow"]:
        has_content = True
        lines.append("🟡 *Due Tomorrow*")
        for a in sorted(groups["tomorrow"], key=lambda x: x.due_at):
            lines.append(f"• {escape_md(a.course_name)}: {escape_md(a.name)} — {day_str(a)}")
        lines.append("")

    if groups["week"]:
        has_content = True
        lines.append("🟢 *This Week*")
        for a in sorted(groups["week"], key=lambda x: x.due_at):
            lines.append(f"• {escape_md(a.course_name)}: {escape_md(a.name)} — {day_str(a)}")
        lines.append("")

    if groups["later"]:
        has_content = True
        lines.append("📅 *Coming Up*")
        for a in sorted(groups["later"], key=lambda x: x.due_at):
            lines.append(f"• {escape_md(a.course_name)}: {escape_md(a.name)} — {day_str(a)}")
        lines.append("")

    if not has_content:
        lines.append("✅ All caught up\\! No pending assignments this week\\.")

    return "\n".join(lines).rstrip()


def send_telegram(text: str) -> None:
    if not TELEGRAM_BOT_TOKEN or not TELEGRAM_CHAT_ID:
        raise ValueError("TELEGRAM_BOT_TOKEN or TELEGRAM_CHAT_ID not set in .env")

    telegram_api = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
    payload = {"chat_id": TELEGRAM_CHAT_ID, "text": text, "parse_mode": "MarkdownV2"}

    try:
        resp = requests.post(telegram_api, json=payload, timeout=15)
        resp.raise_for_status()
        log.info("Telegram message sent successfully")
    except requests.RequestException as e:
        log.warning("MarkdownV2 failed (%s), retrying as plain text", e)
        plain = text.replace("\\!", "!").replace("\\.", ".").replace("\\-", "-")
        for ch in "_*[]()~`>#+=|{}.!\\":
            plain = plain.replace(f"\\{ch}", ch)
        plain = plain.replace("*", "").replace("_", "")
        try:
            resp = requests.post(telegram_api, json={
                "chat_id": TELEGRAM_CHAT_ID,
                "text": plain,
            }, timeout=15)
            resp.raise_for_status()
            log.info("Telegram message sent (plain text fallback)")
        except requests.RequestException as e2:
            raise RuntimeError(f"Telegram send failed: {e2}") from e2


def main() -> None:
    log.info("=== Canvas Deadline Monitor starting ===")

    missing = [k for k in ("CANVAS_API_KEY", "TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID")
               if not os.environ.get(k)]
    if missing:
        log.error("Missing required env vars: %s", ", ".join(missing))
        log.error("Copy .env.example to .env and fill in the values.")
        sys.exit(1)

    try:
        assignments = fetch_assignments()
        log.info("Total pending assignments: %d", len(assignments))
        message = format_message(assignments)
        log.info("Sending to Telegram...")
        send_telegram(message)
        log.info("=== Done ===")
    except RuntimeError as e:
        log.error("Fatal: %s", e)
        telegram_api = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
        try:
            requests.post(telegram_api, json={
                "chat_id": TELEGRAM_CHAT_ID,
                "text": f"⚠️ Canvas Monitor Error\n\n{e}",
            }, timeout=10)
        except Exception:
            pass
        sys.exit(1)
    except Exception as e:
        log.exception("Unexpected error: %s", e)
        sys.exit(1)


if __name__ == "__main__":
    main()
