"""Use parsed DeepDoc output from a configured RAGFlow dataset."""

from hashlib import sha256
import re
from urllib.parse import urlsplit

from bs4 import BeautifulSoup
import httpx

from app.ingestion import Block
from app.package_models import EvidenceRef

ID = re.compile(r"[a-fA-F0-9]{1,64}")
MAX_PDF = 20 * 1024 * 1024


def _refs(name: str, text: str, positions: list) -> list[EvidenceRef]:
    refs = []
    for position in positions:
        try:
            page, left, right, top, bottom = position
            refs.append(EvidenceRef(document=name, page=page, box=(left, top, right, bottom),
                                    text=text[:8000]))
        except (TypeError, ValueError):
            continue
    return refs or [EvidenceRef(document=name, text=text[:8000])]


def deepdoc_blocks(client: httpx.Client, dataset: str, document: str, data: bytes, name: str) -> list[Block]:
    if not ID.fullmatch(dataset) or not ID.fullmatch(document):
        raise ValueError("RAGFlow IDs must be hexadecimal identifiers.")
    path = f"/api/v1/datasets/{dataset}/documents/{document}"
    digest = sha256()
    count = 0
    with client.stream("GET", path) as source:
        source.raise_for_status()
        for chunk in source.iter_bytes():
            count += len(chunk)
            if count > len(data):
                raise ValueError("The RAGFlow document differs from the supplied PDF.")
            digest.update(chunk)
    if digest.digest() != sha256(data).digest():
        raise ValueError("The RAGFlow document differs from the supplied PDF.")
    blocks = []
    seen = set()
    for page in range(1, 101):
        response = client.get(f"{path}/chunks", params={"page": page, "page_size": 50})
        response.raise_for_status()
        payload = response.json()
        if payload.get("code") != 0:
            raise ValueError("RAGFlow did not return parsed chunks.")
        result = payload.get("data")
        if not isinstance(result, dict) or not isinstance(result.get("chunks"), list):
            raise ValueError("Unexpected RAGFlow chunks response.")
        chunks = result["chunks"]
        for chunk in chunks:
            chunk_id = chunk.get("chunk_id", chunk.get("id"))
            if not isinstance(chunk_id, str) or not chunk_id:
                raise ValueError("RAGFlow returned a chunk without an identifier.")
            if chunk_id in seen:
                raise ValueError("RAGFlow returned duplicate chunks across pages.")
            seen.add(chunk_id)
            if chunk.get("available") is False:
                continue
            content = chunk.get("content", "")
            parsed = BeautifulSoup(content, "html.parser")
            text = parsed.get_text(" ", strip=True)
            refs = _refs(name, text, chunk.get("positions") or [])
            for table in parsed.find_all("table"):
                rows = [[cell.get_text(" ", strip=True) for cell in row.find_all(["td", "th"], recursive=False)]
                        for row in table.find_all("tr")]
                blocks.append(Block(text, refs, rows))
            if not parsed.find("table"):
                blocks.append(Block(content, refs))
        if len(chunks) < 50 or (isinstance(result.get("total"), int) and len(seen) >= result["total"]):
            return blocks
    raise ValueError("RAGFlow document exceeds the supported chunk limit.")


def connect(url: str, token: str) -> httpx.Client:
    parsed = urlsplit(url)
    if parsed.scheme != "https" and not (parsed.scheme == "http" and parsed.hostname in {"127.0.0.1", "localhost"}):
        raise ValueError("Configure HTTPS or a loopback HTTP URL for RAGFlow.")
    return httpx.Client(base_url=url, headers={"Authorization": f"Bearer {token}"},
                        timeout=30, follow_redirects=False, trust_env=False)
