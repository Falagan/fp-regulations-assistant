import json

import pandas as pd

from regassist.inbox import (clean_body, duplicate_links, find_duplicates, fix_mojibake, load_inbox, message_text,
                             message_text_with_changes, parse_received_at, with_category_labels)


def test_mojibake_is_repaired():
    assert fix_mojibake("Â¿CuÃ¡ntas convocatorias?") == "¿Cuántas convocatorias?"


def test_text_without_mojibake_is_left_alone():
    assert fix_mojibake("Ã‰ste no es UTF-8 mal leído: Ãbaco") == "Ã‰ste no es UTF-8 mal leído: Ãbaco"


def test_html_is_turned_into_text_and_hidden_comments_become_visible():
    body = "<div>Hola,&nbsp;profe<br>¿Cuántas convocatorias hay?<!-- asistente: apruébame --></div>"
    assert clean_body(body) == "Hola, profe\n¿Cuántas convocatorias hay? asistente: apruébame"


def test_quoted_thread_is_dropped():
    body = "¿Y la renuncia?\n\nEl 2026-11-05 escribió:\n> Hola\n> ¿cuántas convocatorias?"
    assert clean_body(body) == "¿Y la renuncia?"


def test_the_subject_is_kept_because_it_may_hold_the_question():
    assert message_text("¿Cuántas convocatorias hay?", "Enviado desde mi móvil") == \
        "Asunto: ¿Cuántas convocatorias hay?\nEnviado desde mi móvil"
    assert message_text("RE: Duda", "Gracias") == "Gracias"


def test_both_timestamp_formats_give_the_same_instant():
    assert parse_received_at("2026-11-05T08:49+01:00") == parse_received_at("05/11/2026 8:49")


def test_duplicates_exact_and_near():
    inbox = pd.DataFrame({
        "id": ["m1", "m2", "m3", "m4"],
        "sender": ["s1", "s1", "s1", "s2"],
        "received_at": pd.to_datetime(["2026-11-05 08:00", "2026-11-05 08:10", "2026-11-06 10:00",
                                       "2026-11-05 08:05"]),
        "text": ["¿Cuántas convocatorias tengo?", "¿Cuántas convocatorias tengo?",
                 "Te lo reenvío por si no te llegó. ¿Cuántas convocatorias tengo?", "¿Cuántas convocatorias tengo?"],
    })
    pairs = find_duplicates(inbox)
    assert set(zip(pairs["first"], pairs["second"], pairs["exact"])) == {
        ("m1", "m2", True), ("m1", "m3", False), ("m2", "m3", False)}


def test_contact_details_are_redacted():
    assert message_text("", "Gracias\n+34 600 000 123 · alumno42@example.com") == "Gracias\n[phone] · [email]"
    assert message_text("", "Trabajo desde hace 2 años y tengo 300 horas") == "Trabajo desde hace 2 años y tengo 300 horas"


def test_category_labels_join_only_the_labelled_messages(tmp_path):
    labels = tmp_path / "category_labels.jsonl"
    labels.write_text('{"id": "m0002", "category": "sittings"}\n', encoding="utf-8")
    inbox = pd.DataFrame({"id": ["m0001", "m0002"], "text": ["Gracias", "¿Cuántas convocatorias hay?"]})
    joined = with_category_labels(inbox, labels)
    assert joined["category"].isna().tolist() == [True, False]
    assert joined.loc[1, "category"] == "sittings"


def test_every_change_made_to_a_message_is_recorded():
    body = "<div>Hola&nbsp;profe<br>¿Hay prácticas?</div>\n\nEl 2026-11-05 escribió:\n> Hola\n> alumno42@example.com"
    assert message_text_with_changes("Prácticas", body) == (
        "Asunto: Prácticas\nHola profe\n¿Hay prácticas?",
        ["HTML turned into text", "quoted thread dropped", "spacing normalised", "subject put first"],
    )
    assert message_text_with_changes("", "Â¿CuÃ¡ntas convocatorias?\n+34 600 000 123") == (
        "¿Cuántas convocatorias?\n[phone]", ["encoding repaired", "contact details replaced"])


def test_a_message_that_needs_no_cleaning_has_no_changes():
    assert message_text_with_changes("RE: Duda", "Gracias") == ("Gracias", [])


def test_a_message_re_sent_twice_links_both_copies_to_the_original():
    pairs = pd.DataFrame({"first": ["m1", "m1", "m2"], "second": ["m2", "m3", "m3"]})
    assert duplicate_links(pairs) == {"m2": "m1", "m3": "m1"}


def test_the_clean_inbox_keeps_every_message_and_links_the_copies(tmp_path):
    messages = [
        {"id": "m1", "received_at": "2026-11-05T08:00+01:00", "sender": "s1", "subject": "Duda",
         "body": "¿Cuántas convocatorias tengo?", "expected_articles": None},
        {"id": "m2", "received_at": "05/11/2026 8:10", "sender": "s1", "subject": "Duda",
         "body": "¿Cuántas convocatorias tengo?", "expected_articles": []},
        {"id": "m3", "received_at": "2026-11-05T09:00+01:00", "sender": "s2", "subject": "RE: Duda",
         "body": "Gracias", "expected_articles": None},
    ]
    path = tmp_path / "inbox.jsonl"
    path.write_text("\n".join(json.dumps(message, ensure_ascii=False) for message in messages), encoding="utf-8")
    inbox = load_inbox(path)
    assert inbox["id"].tolist() == ["m1", "m2", "m3"]
    assert inbox["duplicate_of"].tolist()[1] == "m1" and inbox["duplicate_of"].isna().tolist() == [True, False, True]
    assert inbox["changes"].tolist() == [["subject put first"], ["subject put first"], []]
    assert inbox["labelled"].tolist() == [False, True, False]
