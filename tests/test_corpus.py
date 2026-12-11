import copy
import json
from datetime import UTC, date, datetime
from pathlib import Path

import httpx
import pandas as pd
import pytest

from regassist.corpus.articles import build_rows, norm_status, parse_update_time, to_frame, validate
from regassist.corpus.boe import download_norm, parse_metadata, parse_versions, split_heading

FIXTURES = Path(__file__).parent / "fixtures"
SAMPLE = (FIXTURES / "boe_sample.xml").read_text(encoding="utf-8")
METADATA = json.loads((FIXTURES / "boe_metadata.json").read_text(encoding="utf-8"))


def sample_table(today: date = date(2026, 10, 2), norm_in_force: bool = True):
    versions = parse_versions(SAMPLE, "BOE-A-2099-1")
    rows = build_rows(versions, "RD 1/2099", norm_in_force, "in force" if norm_in_force else "norm repealed",
                      url_for_block=lambda block: f"https://example.org#{block}", today=today,
                      norm_updated=parse_update_time("20261127T135939Z"))
    return to_frame(rows)


def metadata_with(**fields) -> dict:
    answer = copy.deepcopy(METADATA)
    answer["data"][0].update(fields)
    return answer


def test_only_rule_blocks_are_kept():
    versions = parse_versions(SAMPLE, "BOE-A-2099-1")
    assert {version.block_id for version in versions} == {"a1", "a1-2", "a1-3", "da"}


def test_block_ids_are_not_article_numbers():
    table = sample_table()
    row = table[table["block_id"] == "a1-2"].iloc[0]
    assert (row["heading"], row["number"], row["title"]) == ("Artículo 10", "10", "Requisitos")


def test_the_boe_notes_are_metadata_not_text():
    table = sample_table()
    current = table[(table["block_id"] == "a1") & table["current"]].iloc[0]
    assert "Se modifica" not in current["text"] and "Téngase" not in current["text"]
    assert current["notes"].startswith("Se modifica") and "nulidad" in current["notes"]


def test_quoted_text_an_article_inserts_in_another_norm_is_kept():
    table = sample_table()
    assert "«Artículo 7. Texto insertado" in table[table["block_id"] == "da"].iloc[0]["text"]


def test_only_the_version_that_applies_on_the_date_is_in_force():
    table = sample_table()
    versions = table[table["block_id"] == "a1"].sort_values("version_index")
    assert list(versions["status"]) == ["superseded", "in force"]
    assert list(versions["current"]) == [False, True]
    assert versions["valid_to"].iloc[0] == versions["valid_from"].iloc[1]
    assert "una o dos" in versions["text"].iloc[1]


def test_every_row_keeps_the_date_it_was_decided_on_and_the_consolidated_text_it_comes_from():
    table = sample_table(today=date(2026, 12, 10))
    assert (table["in_force_on"] == pd.Timestamp("2026-12-10")).all()
    assert (table["norm_updated"] == pd.Timestamp("2026-11-27 13:59:39", tz="UTC")).all()


def test_an_article_left_without_content_is_not_in_force():
    table = sample_table()
    current = table[(table["block_id"] == "a1-3") & table["current"]].iloc[0]
    assert not current["in_force"]
    assert current["status"] == "repealed or left without content"


def test_a_repealed_norm_has_nothing_in_force():
    assert not sample_table(norm_in_force=False)["in_force"].any()


def test_a_version_published_for_a_later_date_is_not_yet_in_force_and_the_earlier_one_still_is():
    table = sample_table(today=date(2024, 1, 1))
    versions = table[table["block_id"] == "a1"].sort_values("version_index")
    assert list(versions["status"]) == ["in force", "not yet in force"]
    assert list(versions["current"]) == [True, False]


@pytest.mark.parametrize("paragraph, expected", [
    ("Artículo 125. Convocatorias.", ("Artículo 125", "Convocatorias")),
    ("Disposición adicional séptima.", ("Disposición adicional séptima", "")),
    ("Artículo 2. Definiciones. Otras cosas.", ("Artículo 2", "Definiciones. Otras cosas")),
])
def test_split_heading(paragraph, expected):
    assert split_heading(paragraph) == expected


def test_validate_accepts_the_sample():
    validate(sample_table())
    validate(sample_table(today=date(2024, 1, 1)))


def test_validate_rejects_two_current_versions():
    table = sample_table()
    table.loc[table["block_id"] == "a1", "current"] = True
    with pytest.raises(AssertionError):
        validate(table)


def test_validate_rejects_a_block_without_a_current_version():
    table = sample_table()
    table.loc[table["block_id"] == "a1-2", "current"] = False
    with pytest.raises(AssertionError):
        validate(table)


def test_validate_rejects_an_empty_text():
    table = sample_table()
    table.loc[table["block_id"] == "a1-2", "text"] = " "
    with pytest.raises(AssertionError):
        validate(table)


def test_validate_rejects_rows_decided_on_different_dates():
    table = sample_table()
    table.loc[0, "in_force_on"] = pd.Timestamp("2025-01-01")
    with pytest.raises(AssertionError):
        validate(table)


def test_metadata_of_a_norm_in_force():
    metadata = parse_metadata(METADATA)
    assert (metadata.norm_id, metadata.official_number) == ("BOE-A-2023-16889", "659/2023")
    assert not (metadata.repealed or metadata.annulled or metadata.expired)
    assert metadata.updated == "20261127T135939Z"
    assert parse_update_time(metadata.updated) == datetime(2026, 11, 27, 13, 59, 39, tzinfo=UTC)
    assert norm_status(metadata) == "in force"


@pytest.mark.parametrize("fields, status", [
    ({"estatus_derogacion": "S"}, "norm repealed"),
    ({"estatus_anulacion": "S"}, "norm annulled"),
    ({"vigencia_agotada": "S"}, "norm expired"),
])
def test_metadata_of_a_norm_no_longer_in_force(fields, status):
    assert norm_status(parse_metadata(metadata_with(**fields))) == status


def test_the_text_is_downloaded_again_only_when_the_boe_updates_it(tmp_path):
    answers = {"metadatos": METADATA}
    text_requests = []

    def boe(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/metadatos"):
            return httpx.Response(200, json=answers["metadatos"])
        text_requests.append(request.url.path)
        return httpx.Response(200, text=SAMPLE)

    with httpx.Client(transport=httpx.MockTransport(boe)) as client:
        download_norm("BOE-A-2023-16889", tmp_path, client)
        download_norm("BOE-A-2023-16889", tmp_path, client)
        assert len(text_requests) == 1
        answers["metadatos"] = metadata_with(fecha_actualizacion="20270105T090000Z")
        metadata, xml_path = download_norm("BOE-A-2023-16889", tmp_path, client)
    assert len(text_requests) == 2
    assert metadata.updated == "20270105T090000Z" and xml_path.read_text(encoding="utf-8") == SAMPLE

