"""Load the inbox and turn each raw message into the text the rest of the system reads."""

import html
import json
import re
import unicodedata
from datetime import datetime
from pathlib import Path

import pandas as pd

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
INBOX_FILE = REPOSITORY_ROOT / "inbox" / "inbox.jsonl"
CATEGORIES_FILE = REPOSITORY_ROOT / "triage" / "categories.json"
CATEGORY_LABELS_FILE = REPOSITORY_ROOT / "triage" / "category_labels.jsonl"

# Two characters that almost never appear in Spanish or Galician text, and always appear when UTF-8 bytes
# were decoded as Latin-1: "á" (C3 A1) becomes "Ã¡", "¿" (C2 BF) becomes "Â¿".
MOJIBAKE_MARKERS = ("Ã", "Â")
QUOTE_HEADER = re.compile(r"\n\s*(El|O) .{0,40}(escribió|escribiu):\s*\n.*", re.DOTALL)


def load_categories(path: Path = CATEGORIES_FILE) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def category_ids(path: Path = CATEGORIES_FILE) -> list[str]:
    return [category["id"] for category in load_categories(path)["categories"]]


def parse_received_at(value: str) -> pd.Timestamp:
    """Two formats coexist: ISO 8601 with offset, and day-first local time ('05/11/2026 8:49')."""
    if "T" in value:
        return pd.Timestamp(datetime.fromisoformat(value)).tz_convert("Europe/Madrid")
    return pd.Timestamp(datetime.strptime(value, "%d/%m/%Y %H:%M")).tz_localize("Europe/Madrid")


def fix_mojibake(text: str) -> str:
    if not any(marker in text for marker in MOJIBAKE_MARKERS):
        return text
    try:
        return text.encode("latin-1").decode("utf-8")
    except (UnicodeEncodeError, UnicodeDecodeError):
        return text


def strip_html(text: str) -> str:
    if "<" not in text and "&" not in text:
        return text
    text = re.sub(r"<br\s*/?>|</p>|</div>", "\n", text, flags=re.IGNORECASE)
    text = re.sub(r"<!--.*?-->", lambda match: match.group(0)[4:-3], text, flags=re.DOTALL)
    text = re.sub(r"<[^>]+>", "", text)
    return html.unescape(text)


def drop_quoted_thread(text: str) -> str:
    """Remove a quoted earlier message ('El 2026-11-05 escribió:' followed by '> ' lines)."""
    without_header = QUOTE_HEADER.sub("", text)
    lines = without_header.splitlines()
    kept = [line for line in lines if not line.lstrip().startswith(">")]
    return "\n".join(kept) if len(kept) < len(lines) else without_header


def normalise_spacing(text: str) -> str:
    """One form for accented letters (NFC), plain spaces, no runs of spaces or of blank lines, no outer spaces."""
    text = unicodedata.normalize("NFC", text).replace("\xa0", " ")
    text = re.sub(r"[ \t]+", " ", text)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def redact_contacts(text: str) -> str:
    """Replace e-mail addresses and phone numbers: no step of the assistant needs them."""
    text = re.sub(r"[\w.+-]+@[\w-]+\.[\w.-]+", "[email]", text)
    return re.sub(r"(?<!\w)(\+\d{2}[\s-]?)?\d{3}[\s-]?\d{3}[\s-]?\d{3}(?!\w)", "[phone]", text)


# The steps that turn a raw body into clean text, in the order they run, each with the name recorded when it
# changes a message.
CLEANING_STEPS = [
    ("encoding repaired", fix_mojibake),
    ("HTML turned into text", strip_html),
    ("quoted thread dropped", drop_quoted_thread),
    ("spacing normalised", normalise_spacing),
]


def clean_body_with_changes(body: str) -> tuple[str, list[str]]:
    """The cleaned text, and the names of the cleaning steps that changed it."""
    changes = []
    for name, step in CLEANING_STEPS:
        cleaned = step(body)
        if cleaned != body:
            changes.append(name)
        body = cleaned
    return body, changes


def clean_body(body: str) -> str:
    return clean_body_with_changes(body)[0]


def message_text_with_changes(subject: str, body: str) -> tuple[str, list[str]]:
    """What a model receives, and every change made to get it from the body.

    The text is the cleaned body with contact details replaced, after the subject unless the subject is a reply's
    'RE:' line. The subject matters: some students write the whole question there and leave the body empty.
    """
    cleaned, changes = clean_body_with_changes(body)
    text = redact_contacts(cleaned)
    if text != cleaned:
        changes.append("contact details replaced")
    subject, subject_changes = clean_body_with_changes(subject)
    if subject and not subject.lower().startswith(("re:", "fwd:")):
        changes += [change for change in subject_changes if change not in changes] + ["subject put first"]
        text = f"Asunto: {subject}\n{text}".strip()
    return text, changes


def message_text(subject: str, body: str) -> str:
    return message_text_with_changes(subject, body)[0]


def load_inbox(path: Path = INBOX_FILE) -> pd.DataFrame:
    """The inbox as a table: one row per message, none dropped.

    Besides the raw fields: `text`, what a model reads; `changes`, the cleaning steps that made it differ from the
    body; `labelled`; and `duplicate_of`, for a message that repeats an earlier one, the message it repeats.
    """
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    inbox = pd.DataFrame(rows)
    inbox["received_at"] = inbox["received_at"].map(parse_received_at)
    texts = [message_text_with_changes(subject, body) for subject, body in zip(inbox["subject"], inbox["body"])]
    inbox["text"] = [text for text, _ in texts]
    inbox["changes"] = [changes for _, changes in texts]
    inbox["labelled"] = inbox["expected_articles"].notna()
    inbox["duplicate_of"] = inbox["id"].map(duplicate_links(find_duplicates(inbox)))
    return inbox


def with_category_labels(inbox: pd.DataFrame, path: Path = CATEGORY_LABELS_FILE) -> pd.DataFrame:
    """The inbox with each labelled message's category from the triage labels; the others get none."""
    labels = pd.read_json(path, lines=True, dtype={"id": str, "category": str})
    return inbox.merge(labels, on="id", how="left")


def normalised_for_duplicates(text: str) -> str:
    text = unicodedata.normalize("NFKD", text.lower())
    text = "".join(char for char in text if not unicodedata.combining(char))
    return re.sub(r"[^a-z0-9]+", " ", text).strip()


def find_duplicates(inbox: pd.DataFrame, window_hours: float = 72, min_overlap: float = 0.8) -> pd.DataFrame:
    """Pairs of messages from the same sender, close in time, whose words mostly overlap.

    overlap = |shared words| / |words of the shorter message|: a re-sent message that adds a sentence still
    overlaps fully with the original. An overlap of 1 with identical texts is an exact duplicate.
    """
    words = {
        row.id: set(normalised_for_duplicates(row.text).split()) for row in inbox.itertuples()
    }
    pairs = []
    for _, group in inbox.sort_values("received_at").groupby("sender"):
        rows = list(group.itertuples())
        for i, first in enumerate(rows):
            for second in rows[i + 1:]:
                hours = (second.received_at - first.received_at).total_seconds() / 3600
                if hours > window_hours:
                    break
                shorter = min(len(words[first.id]), len(words[second.id])) or 1
                overlap = len(words[first.id] & words[second.id]) / shorter
                if overlap >= min_overlap:
                    exact = normalised_for_duplicates(first.text) == normalised_for_duplicates(second.text)
                    pairs.append({"first": first.id, "second": second.id, "hours_apart": round(hours, 1),
                                  "overlap": round(overlap, 2), "exact": exact})
    return pd.DataFrame(pairs, columns=["first", "second", "hours_apart", "overlap", "exact"])


def duplicate_links(pairs: pd.DataFrame) -> dict[str, str]:
    """For each later message of a pair, the earliest message it repeats.

    Expects the pairs as find_duplicates returns them, the earlier message first, in time order within a sender:
    when a message is re-sent twice, both copies point to the original.
    """
    links: dict[str, str] = {}
    for first, second in zip(pairs["first"], pairs["second"]):
        links.setdefault(second, links.get(first, first))
    return links
