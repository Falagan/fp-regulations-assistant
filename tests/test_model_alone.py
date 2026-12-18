import pandas as pd

from regassist.llm import MockModel, ScriptedModel
from regassist.model_alone import ArticleClaims, article_key, ask_model_alone, check_claims, lookup, norm_id_for


def table() -> pd.DataFrame:
    """A few rows shaped like the table of articles: article 125 with two versions, and a repealed one."""
    return pd.DataFrame([
        {"article_id": "BOE-A-2023-16889/a1-37", "norm_id": "BOE-A-2023-16889", "number": "125",
         "heading": "Artículo 125", "text": "Cuatro convocatorias.", "version_index": 0, "current": False,
         "in_force": False, "status": "superseded", "valid_from": "2023-07-20", "url": "u"},
        {"article_id": "BOE-A-2023-16889/a1-37", "norm_id": "BOE-A-2023-16889", "number": "125",
         "heading": "Artículo 125", "text": "Cuatro convocatorias, dos por curso.", "version_index": 1,
         "current": True, "in_force": True, "status": "in force", "valid_from": "2024-06-01", "url": "u"},
        {"article_id": "BOE-A-2022-5139/a9", "norm_id": "BOE-A-2022-5139", "number": "adicional cuarta",
         "heading": "Disposición adicional cuarta", "text": "(Derogada)", "version_index": 1, "current": True,
         "in_force": False, "status": "repealed or left without content", "valid_from": "2024-01-01", "url": "u"},
    ])


def test_the_ways_a_model_names_a_norm():
    assert norm_id_for("Real Decreto 659/2023, de 18 de julio") == "BOE-A-2023-16889"
    assert norm_id_for("Ley Orgánica 3/2022") == "BOE-A-2022-5139"
    assert norm_id_for("Decreto 20/2026") is None


def test_the_ways_a_model_names_an_article():
    assert article_key("Artículo 125.2") == "125"
    assert article_key("art. 25 bis") == "25 bis"
    assert article_key("Disposición adicional cuarta") == "adicional cuarta"


def test_lookup_gives_the_current_version():
    found = lookup(table(), "RD 659/2023", "art. 125")
    assert found["exists"] and found["in_force"] and found["text"] == "Cuatro convocatorias, dos por curso."


def test_lookup_of_an_article_that_does_not_exist_or_a_norm_outside_the_corpus():
    assert not lookup(table(), "RD 659/2023", "999")["exists"]
    missing = lookup(table(), "Decreto 20/2026", "5")
    assert not missing["norm_in_corpus"] and not missing["exists"]


def test_lookup_of_a_repealed_provision_says_it_is_not_in_force():
    found = lookup(table(), "LO 3/2022", "Disposición adicional cuarta")
    assert found["exists"] and not found["in_force"] and found["status"].startswith("repealed")


def test_check_claims_marks_the_expected_articles():
    claims, _ = ask_model_alone(MockModel(), "¿Cuántas convocatorias tengo?")
    checked = check_claims(table(), "m1", claims, expected=["BOE-A-2023-16889/a1-37"])
    assert list(checked["expected"]) == [True] and list(checked["in_force"]) == [True]


def test_an_invalid_answer_gives_no_claims_and_keeps_the_raw_text():
    claims, raw = ask_model_alone(ScriptedModel(["El artículo 125 del RD 659/2023."]), "pregunta")
    assert claims is None and "125" in raw
    assert check_claims(table(), "m1", claims).empty
    assert isinstance(ArticleClaims.model_json_schema(), dict)
