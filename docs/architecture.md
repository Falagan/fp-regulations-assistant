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
