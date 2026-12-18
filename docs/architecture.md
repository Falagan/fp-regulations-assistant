# Architecture

What each file of the repository is for, and how the parts connect. Each module's docstrings say what its functions guarantee, and its tests show it.

## What each file is for

| Path | What it is |
| --- | --- |
| [`norms.toml`](../norms.toml) | The norms of the corpus: for each one, its BOE identifier, its short name, where it is downloaded from, and the version of the repository in which it joins the corpus |
| [`regassist/corpus/boe.py`](../regassist/corpus/boe.py) | The BOE consolidated-legislation API: a norm's metadata, its XML saved under `data/raw/`, and the XML split into one record per version of each rule block, with the BOE's notes kept apart from the text |
| [`regassist/corpus/articles.py`](../regassist/corpus/articles.py) | The table of articles: one row per version, which version applies on a given date and whether it is in force, and `validate`, with the guarantees the rest of the code relies on |
| [`regassist/corpus/build.py`](../regassist/corpus/build.py) | The command that builds `data/articles.parquet` from the norms of `norms.toml`: `python -m regassist.corpus.build` |
| [`00_building_the_table.ipynb`](../00_building_the_table.ipynb) | How the code builds the table of articles, what in the API's data is not what it seems, and the decisions |
| [`inbox/`](../inbox/README.md) | The synthetic inbox, `inbox.jsonl`, and the description of its fields |
| [`regassist/inbox.py`](../regassist/inbox.py) | `load_inbox`: the inbox as a table, each field with its type, the text a model reads, the cleaning steps that changed it, and the message that each duplicate repeats |
| [`triage/`](../triage/README.md) | The eight categories of messages, with the rules for borderline cases, and the category of each labelled message |
| [`00_cleaning_the_inbox.ipynb`](../00_cleaning_the_inbox.ipynb) | The inbox's problems, the decision on each, the kinds of messages that arrive, and the categories |
| [`settings.example.toml`](../settings.example.toml) | Which model runs: the mock, a local one or a hosted one, each a table of fields. Copied to `settings.toml`, which Git ignores; a key goes in `.env`, never in a settings file |
| [`regassist/llm.py`](../regassist/llm.py) | The models: one client for any chat-completions endpoint, local or hosted; the mock, with a fixed valid answer for each kind of request; stand-ins for tests; `make_model`, which reads the settings |
| [`regassist/reader.py`](../regassist/reader.py) | The reader: `MessageFields`, the schema of its answer; `read_message`, a message in and validated fields out, or a status that says why there are none; `read_messages` and `save_results` for a run |
| [`regassist/model_alone.py`](../regassist/model_alone.py) | Asking a model which articles answer a question with no norm given, and looking up each article it names in the table of articles |
| [`01_the_reader.ipynb`](../01_the_reader.ipynb) | Step 1: the model alone, the reader's schema and its decisions on invalid answers, and a few messages read by a local and a hosted model |
| `results/` | Saved runs of a model, one JSON object per line, so that every count can be computed again without the model |
| [`tests/test_llm.py`](../tests/test_llm.py), [`tests/test_reader.py`](../tests/test_reader.py), [`tests/test_model_alone.py`](../tests/test_model_alone.py) | Tests of the settings, the reader and the look-up, with the mock and scripted models: no model, no network |
| [`tests/test_corpus.py`](../tests/test_corpus.py) | Tests of the table's code, on samples saved in `tests/fixtures/`, without the network |
| [`tests/test_inbox.py`](../tests/test_inbox.py) | Tests of the inbox's loading and cleaning, on messages written in the tests |
| [`requirements.txt`](../requirements.txt), [`pyproject.toml`](../pyproject.toml) | The libraries the code imports, with minimum versions |
| `data/` | Not in the repository: the code creates it, with the downloaded norms and the table of articles |

## How the parts fit together

```text
norms.toml
    │  regassist/corpus/build.py
    │  (boe.py reads the API, articles.py turns versions into rows)
    ▼
data/articles.parquet
```

The inbox has a path of its own:

```text
inbox/inbox.jsonl
    │  regassist/inbox.py: load_inbox
    ▼
the clean inbox: a table, rebuilt on each call
    │  with_category_labels
    ▼
the labelled messages with their categories, from triage/
```

The reader, from step 1:

```text
the clean inbox (column `text`)
    │  regassist/reader.py: read_message, with the model of settings.toml (regassist/llm.py: make_model)
    ▼
one result per message: status (ok, needs_review, model_unavailable, empty), the validated fields, the errors
```
