"""Build the table of articles from the norms listed in norms.toml.

    python -m regassist.corpus.build              # every norm in norms.toml
    python -m regassist.corpus.build --step v0.0  # only the norms that join the corpus up to v0.0
"""

import argparse
from datetime import date

import httpx
import pandas as pd

from regassist.corpus import boe
from regassist.corpus.articles import (ARTICLES_FILE, RAW_DIR, build_rows, load_norm_list, norm_status,
                                      parse_update_time, to_frame, validate)


def consolidated_rows(norm: dict, client: httpx.Client, today: date) -> list[dict]:
    metadata, xml_path = boe.download_norm(norm["id"], RAW_DIR, client)
    versions = boe.parse_versions(xml_path.read_text(encoding="utf-8"), norm["id"])
    return build_rows(
        versions, norm["name"], norm_status(metadata) == "in force", norm_status(metadata),
        url_for_block=lambda block_id: f"https://www.boe.es/buscar/act.php?id={norm['id']}#{block_id}",
        today=today,
        norm_updated=parse_update_time(metadata.updated),
    )


def build_table(step: str | None, today: date) -> pd.DataFrame:
    rows: list[dict] = []
    with httpx.Client(timeout=60, follow_redirects=True) as client:
        for norm in load_norm_list(step):
            match norm["source"]:
                case "boe-consolidated":
                    rows += consolidated_rows(norm, client, today)
                case other:
                    raise ValueError(f"unknown source {other!r} for {norm['id']}")
    table = to_frame(rows)
    validate(table)
    return table


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--step", default=None, help="only the norms that join the corpus up to this step, e.g. v0.0")
    parser.add_argument("--today", default=None, help="the date on which 'in force' is decided (YYYY-MM-DD)")
    arguments = parser.parse_args()
    today = date.fromisoformat(arguments.today) if arguments.today else date.today()
    table = build_table(arguments.step, today)
    ARTICLES_FILE.parent.mkdir(parents=True, exist_ok=True)
    table.to_parquet(ARTICLES_FILE, index=False)
    summary = table.groupby("norm").agg(rows=("row_id", "size"), in_force=("in_force", "sum"))
    print(summary.to_string())
    print(f"{len(table)} rows, {int(table['in_force'].sum())} in force on {today} -> {ARTICLES_FILE}")


if __name__ == "__main__":
    main()
