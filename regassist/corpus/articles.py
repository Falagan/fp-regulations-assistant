"""The table of articles: one row per version of each article, with the metadata an answer needs."""

import tomllib
from collections.abc import Callable
from dataclasses import asdict
from datetime import UTC, date, datetime
from pathlib import Path

import pandas as pd

from regassist.corpus.boe import BlockVersion, NormMetadata, article_number, provision_kind

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
NORMS_FILE = REPOSITORY_ROOT / "norms.toml"
DATA_DIR = REPOSITORY_ROOT / "data"
RAW_DIR = DATA_DIR / "raw"
ARTICLES_FILE = DATA_DIR / "articles.parquet"

# A version whose whole text is one of these markers keeps its place in the norm but has no rule left.
EMPTY_MARKERS = {"(sin contenido)", "(derogado)", "(derogada)", "(suprimido)", "(suprimida)", "(anulado)"}

COLUMNS = [
    "row_id", "article_id", "norm_id", "norm", "norm_updated", "block_id", "kind", "heading", "number", "title",
    "text", "notes", "introduced_by", "valid_from", "valid_to", "version_index", "n_versions", "current",
    "in_force", "status", "in_force_on", "url",
]


def load_norm_list(step: str | None = None) -> list[dict]:
    """The norms of norms.toml, optionally only those that join the corpus up to a given step."""
    norms = tomllib.loads(NORMS_FILE.read_text(encoding="utf-8"))["norm"]
    if step is None:
        return norms
    return [norm for norm in norms if norm["step"] <= step]


def is_empty_version(text: str) -> bool:
    return text.strip().lower() in EMPTY_MARKERS or not text.strip()


def parse_date(yyyymmdd: str) -> date | None:
    return date(int(yyyymmdd[:4]), int(yyyymmdd[4:6]), int(yyyymmdd[6:8])) if yyyymmdd else None


def parse_update_time(timestamp: str) -> datetime | None:
    """'20261127T135939Z', the API's fecha_actualizacion, as a time in UTC."""
    return datetime.strptime(timestamp, "%Y%m%dT%H%M%SZ").replace(tzinfo=UTC) if timestamp else None


def norm_status(metadata: NormMetadata) -> str:
    if metadata.repealed:
        return "norm repealed"
    if metadata.annulled:
        return "norm annulled"
    if metadata.expired:
        return "norm expired"
    return "in force"


def build_rows(
    versions: list[BlockVersion],
    norm_name: str,
    norm_in_force: bool,
    norm_status_text: str,
    url_for_block: Callable[[str], str],
    today: date,
    norm_updated: datetime | None = None,
) -> list[dict]:
    """Turn the versions of one norm into table rows, deciding which version of each block applies on `today`.

    A version applies from its date until the next version's date. On `today`, the version that applies is the
    block's current one; earlier versions are superseded and later ones, already published, not yet in force.
    """
    rows = []
    for version in versions:
        record = asdict(version)
        valid_from = parse_date(version.valid_from)
        later = [
            other for other in versions
            if other.block_id == version.block_id and other.version_index == version.version_index + 1
        ]
        valid_to = parse_date(later[0].valid_from) if later else None
        if valid_from and valid_from > today:
            status = "not yet in force"
        elif valid_to and valid_to <= today:
            status = "superseded"
        elif is_empty_version(version.text):
            status = "repealed or left without content"
        elif not norm_in_force:
            status = norm_status_text
        else:
            status = "in force"
        rows.append({
            "row_id": f"{version.norm_id}/{version.block_id}@{version.valid_from}",
            "article_id": f"{version.norm_id}/{version.block_id}",
            "norm_id": version.norm_id,
            "norm": norm_name,
            "norm_updated": norm_updated,
            "block_id": version.block_id,
            "kind": provision_kind(version.heading),
            "heading": version.heading,
            "number": article_number(version.heading),
            "title": version.title,
            "text": record["text"],
            "notes": version.notes,
            "introduced_by": version.introduced_by,
            "valid_from": valid_from,
            "valid_to": valid_to,
            "version_index": version.version_index,
            "n_versions": version.n_versions,
            "current": status not in {"superseded", "not yet in force"},
            "in_force": status == "in force",
            "status": status,
            "in_force_on": today,
            "url": url_for_block(version.block_id),
        })
    return rows


def to_frame(rows: list[dict]) -> pd.DataFrame:
    frame = pd.DataFrame(rows, columns=COLUMNS)
    for column in ["valid_from", "valid_to", "in_force_on"]:
        frame[column] = pd.to_datetime(frame[column])
    frame["norm_updated"] = pd.to_datetime(frame["norm_updated"], utc=True)
    return frame


def validate(table: pd.DataFrame) -> None:
    """The guarantees the rest of the code relies on; raises AssertionError on the first one broken."""
    assert table["row_id"].is_unique, "row_id must identify one version of one block"
    assert table["in_force_on"].notna().all() and table["in_force_on"].nunique() == 1, \
        "every row must be decided on the same date"
    current = table[table["current"]]
    started = table[table["valid_from"].isna() | (table["valid_from"] <= table["in_force_on"])]
    assert current["article_id"].is_unique and set(current["article_id"]) == set(started["article_id"]), \
        "each block must have exactly one current version, unless every version of it starts after that date"
    assert set(table.loc[table["in_force"], "row_id"]) <= set(current["row_id"]), "only current versions can be in force"
    assert table["heading"].str.strip().str.len().gt(0).all() and table["text"].str.strip().str.len().gt(0).all(), \
        "every row needs a heading and a text"


def load_articles(path: Path = ARTICLES_FILE) -> pd.DataFrame:
    table = pd.read_parquet(path)
    validate(table)
    return table


def in_force_articles(table: pd.DataFrame) -> pd.DataFrame:
    return table[table["in_force"]].reset_index(drop=True)

