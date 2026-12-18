"""Asking the model alone: which articles answer a question, with no norm given, and checking what it names.

A model asked about the regulations answers fluently and names articles. Nothing in its answer says whether those
articles exist, say what it claims, or are in force: each one is looked up here in the table of articles.
Whether an article *says what the model says* is decided by reading: `check_claims` puts the claim next to the
article's text so that a person can judge it.
"""

import re
import unicodedata

import pandas as pd
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from regassist.llm import ChatModel, ModelUnavailable
from regassist.reader import extract_json


class ArticleClaim(BaseModel):
    model_config = ConfigDict(extra="forbid")

    norm: str = Field(description="The norm, as its short name: for example 'LO 3/2022' or 'RD 659/2023'")
    article: str = Field(description="The article number, for example '125', or the provision, for example "
                                     "'adicional cuarta'")
    claim: str = Field(description="What that article says that answers the question, in one sentence")


class ArticleClaims(BaseModel):
    model_config = ConfigDict(extra="forbid", title="ArticleClaims")

    articles: list[ArticleClaim] = Field(max_length=8)


SYSTEM = """You are an expert in Spanish and Galician vocational-training (FP) regulations. A student asks a question. Say which articles of which norms answer it, and what each article says that answers it.
Answer with only a JSON object: {"articles": [{"norm": "...", "article": "...", "claim": "..."}]}. Name the norm by its short name, such as "LO 3/2022" or "RD 659/2023", and the article by its number."""


def ask_model_alone(model: ChatModel, question: str, max_tokens: int = 800) -> tuple[ArticleClaims | None, str]:
    """The articles the model names for a question, and its raw answer; None when the answer isn't valid."""
    messages = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": question}]
    try:
        reply = model.complete(messages, schema=ArticleClaims.model_json_schema(), max_tokens=max_tokens)
    except ModelUnavailable as error:
        return None, f"model unavailable: {error}"
    try:
        return ArticleClaims.model_validate_json(extract_json(reply.content)), reply.content
    except ValidationError:
        return None, reply.content


# The ways a model may name the norms of the corpus, normalised by `normalise`, and the BOE id of each.
NORM_ALIASES = {
    "BOE-A-2022-5139": ["lo 3/2022", "ley organica 3/2022", "ley 3/2022", "loifp"],
    "BOE-A-2023-16889": ["rd 659/2023", "real decreto 659/2023", "decreto 659/2023"],
}


def normalise(text: str) -> str:
    text = unicodedata.normalize("NFKD", text.lower())
    text = "".join(char for char in text if not unicodedata.combining(char))
    return re.sub(r"\s+", " ", re.sub(r"[.,;:()]", " ", text)).strip()


def norm_id_for(name: str) -> str | None:
    """The BOE id of a norm as a model names it, or None if it isn't one of the corpus."""
    name = normalise(name)
    for norm_id, aliases in NORM_ALIASES.items():
        if norm_id.lower() in name or any(alias in name for alias in aliases):
            return norm_id
    return None


def article_key(article: str) -> str:
    """'Artículo 25.3', 'art. 25', '25 bis' -> '25', '25', '25 bis'; 'Disposición adicional cuarta' -> 'adicional cuarta'.

    A paragraph number (25.3) points into the article: the article is what the table has a row for.
    """
    article = normalise(article)
    article = re.sub(r"^(articulo|art)\s*", "", article)
    article = re.sub(r"^disposicion\s+", "", article)
    match = re.match(r"^(\d+)(?:\s*(bis|ter|quater))?", article)
    if match:
        return " ".join(part for part in match.groups() if part)
    return article


def lookup(table: pd.DataFrame, norm: str, article: str) -> dict:
    """What the table says about one article a model named: whether it exists, its current version and its status.

    Expects the table of articles (regassist.corpus.articles): one row per version of each block.
    """
    norm_id = norm_id_for(norm)
    found = {"norm_id": norm_id, "norm_in_corpus": norm_id is not None, "exists": False, "article_id": None,
             "heading": None, "status": None, "in_force": False, "valid_from": None, "text": None, "url": None}
    if norm_id is None:
        return found
    key = article_key(article)
    rows = table[(table["norm_id"] == norm_id) & (table["number"].fillna("").map(normalise) == key)]
    if rows.empty:
        return found
    current = rows[rows["current"]]
    row = (current if not current.empty else rows.sort_values("version_index")).iloc[-1]
    return found | {"exists": True, "article_id": row["article_id"], "heading": row["heading"],
                    "status": row["status"], "in_force": bool(row["in_force"]), "valid_from": row["valid_from"],
                    "text": row["text"], "url": row["url"]}


def check_claims(table: pd.DataFrame, question_id: str, claims: ArticleClaims | None,
                 expected: list[str] | None = None) -> pd.DataFrame:
    """One row per article the model named, with what the table says about it, and whether it was expected.

    `expected` are the article ids of the inbox's labels for the question: an article that exists and is in force
    may still not be one that answers it.
    """
    rows = []
    for claim in (claims.articles if claims else []):
        found = lookup(table, claim.norm, claim.article)
        rows.append({"question_id": question_id, "norm": claim.norm, "article": claim.article, "claim": claim.claim}
                    | found | {"expected": found["article_id"] in (expected or [])})
    return pd.DataFrame(rows)
