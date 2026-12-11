"""Download consolidated state norms from the BOE open-data API and split them into articles.

The API serves each consolidated norm as XML: a list of <bloque> elements (preamble, headings, articles,
provisions, annexes), and inside each block one <version> per wording the block has had, each with the
date from which it applied and the identifier of the norm that introduced it.
API documentation: https://www.boe.es/datosabiertos/documentos/APIconsolidada.pdf
"""

import json
import re
import xml.etree.ElementTree as ET
from dataclasses import asdict, dataclass
from pathlib import Path

import httpx

API_ROOT = "https://www.boe.es/datosabiertos/api/legislacion-consolidada/id"

# Block types that carry rules. Headings ("encabezado") hold titles of titles, chapters and sections, but
# also, in some norms, whole annexes; the preamble and the signature carry no rule.
RULE_BLOCK_TYPES = {"precepto"}

# Notes the BOE adds to the consolidated text: not part of the rule. They come inside <blockquote> elements,
# with two spellings of the class, and some as ordinary paragraphs that start with an editorial formula
# (for example, a Constitutional Court ruling that annulled part of the article). A <blockquote> can also
# hold quoted text that an article inserts into another norm: that one is part of the article.
NOTE_CLASSES = {"nota_pie", "nota-pie"}
NOTE_PREFIXES = ("Téngase en cuenta", "Se declara la inconstitucionalidad", "Se declara la nulidad")

PROVISION_KINDS = [
    ("Disposición adicional", "additional provision"),
    ("Disposición transitoria", "transitional provision"),
    ("Disposición derogatoria", "repealing provision"),
    ("Disposición final", "final provision"),
    ("Disposición", "provision"),
    ("Artículo", "article"),
]


@dataclass(frozen=True)
class NormMetadata:
    norm_id: str
    title: str
    rank: str
    official_number: str
    published: str
    in_force_from: str
    repealed: bool
    annulled: bool
    expired: bool
    updated: str
    consolidation: str
    url: str


@dataclass(frozen=True)
class BlockVersion:
    norm_id: str
    block_id: str
    block_type: str
    heading: str
    title: str
    text: str
    notes: str
    introduced_by: str
    valid_from: str
    version_index: int
    n_versions: int


def parse_metadata(answer: dict) -> NormMetadata:
    """The fields of the API's metadata answer that the table needs."""
    data = answer["data"][0]
    return NormMetadata(
        norm_id=data["identificador"],
        title=data["titulo"],
        rank=data["rango"]["texto"],
        official_number=data.get("numero_oficial", ""),
        published=data["fecha_publicacion"],
        in_force_from=data["fecha_vigencia"],
        repealed=data["estatus_derogacion"] == "S",
        annulled=data.get("estatus_anulacion") == "S",
        expired=data["vigencia_agotada"] == "S",
        updated=data["fecha_actualizacion"],
        consolidation=data.get("estado_consolidacion", {}).get("texto", ""),
        url=data["url_html_consolidada"],
    )


def fetch_metadata(norm_id: str, client: httpx.Client) -> NormMetadata:
    response = client.get(f"{API_ROOT}/{norm_id}/metadatos", headers={"Accept": "application/json"})
    response.raise_for_status()
    return parse_metadata(response.json())


def fetch_text_xml(norm_id: str, client: httpx.Client) -> str:
    response = client.get(f"{API_ROOT}/{norm_id}/texto", headers={"Accept": "application/xml"})
    response.raise_for_status()
    return response.text


def download_norm(norm_id: str, raw_dir: Path, client: httpx.Client) -> tuple[NormMetadata, Path]:
    """Return the norm's metadata, always fetched fresh, and its XML, saved under raw_dir.

    The XML is downloaded the first time, and again whenever the metadata says the BOE has updated the consolidated
    text since the saved copy: the metadata of that copy is saved next to it, so that the metadata returned always
    describes the XML on disk.
    """
    raw_dir.mkdir(parents=True, exist_ok=True)
    xml_path = raw_dir / f"{norm_id}.xml"
    saved_metadata_path = raw_dir / f"{norm_id}.metadata.json"
    metadata = fetch_metadata(norm_id, client)
    saved_updated = (json.loads(saved_metadata_path.read_text(encoding="utf-8"))["updated"]
                     if saved_metadata_path.exists() else None)
    if not xml_path.exists() or saved_updated != metadata.updated:
        xml_path.write_text(fetch_text_xml(norm_id, client), encoding="utf-8")
        saved_metadata_path.write_text(json.dumps(asdict(metadata), ensure_ascii=False, indent=2), encoding="utf-8")
    return metadata, xml_path


def clean_text(text: str) -> str:
    """Collapse whitespace, including the non-breaking spaces the BOE uses after 'Artículo'."""
    return re.sub(r"\s+", " ", text.replace("\xa0", " ")).strip()


def element_text(element: ET.Element) -> str:
    return clean_text("".join(element.itertext()))


def split_heading(first_paragraph: str) -> tuple[str, str]:
    """'Artículo 125. Convocatorias.' -> ('Artículo 125', 'Convocatorias'); a provision may have no title."""
    heading, _, title = first_paragraph.partition(". ")
    return heading.rstrip("."), title.rstrip(".")


def parse_versions(xml_text: str, norm_id: str) -> list[BlockVersion]:
    """Every version of every rule block, in document order."""
    root = ET.fromstring(xml_text)
    versions: list[BlockVersion] = []
    for block in root.iter("bloque"):
        if block.get("tipo") not in RULE_BLOCK_TYPES:
            continue
        block_versions = block.findall("version")
        for index, version in enumerate(block_versions):
            body, notes = split_notes(version)
            first = element_text(body[0]) if body else clean_text(block.get("titulo", ""))
            heading, title = split_heading(first)
            versions.append(
                BlockVersion(
                    norm_id=norm_id,
                    block_id=block.get("id", ""),
                    block_type=block.get("tipo", ""),
                    heading=heading,
                    title=title,
                    text="\n".join(element_text(p) for p in body[1:] if element_text(p)),
                    notes=" ".join(notes),
                    introduced_by=version.get("id_norma", ""),
                    valid_from=version.get("fecha_vigencia", ""),
                    version_index=index,
                    n_versions=len(block_versions),
                )
            )
    return versions


def is_note(paragraph: ET.Element, inside_quote: bool) -> bool:
    return paragraph.get("class") in NOTE_CLASSES or (inside_quote and element_text(paragraph).startswith(NOTE_PREFIXES))


def split_notes(version: ET.Element) -> tuple[list[ET.Element], list[str]]:
    """The paragraphs of the rule, in order, and the texts of the BOE's notes."""
    body: list[ET.Element] = []
    notes: list[str] = []
    for element in version:
        if element.tag == "blockquote":
            for paragraph in element.iter("p"):
                (notes.append(element_text(paragraph)) if is_note(paragraph, True) else body.append(paragraph))
        elif element.tag in {"p", "table"}:
            (notes.append(element_text(element)) if is_note(element, False) else body.append(element))
    return body, notes


def provision_kind(heading: str) -> str:
    for prefix, kind in PROVISION_KINDS:
        if heading.startswith(prefix):
            return kind
    return "other"


def article_number(heading: str) -> str:
    """'Artículo 125' -> '125'; 'Disposición adicional cuarta' -> 'adicional cuarta'."""
    if heading.startswith("Artículo"):
        return heading.removeprefix("Artículo").strip()
    return heading.removeprefix("Disposición").strip()
