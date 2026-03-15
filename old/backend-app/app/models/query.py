"""Search query and result models for Unit 2: Hybrid Search Engine."""

from enum import Enum

from pydantic import BaseModel


class ExpandedQuery(BaseModel):
    original: str
    expanded: str
    synonyms_applied: list[dict]
    embedding_text: str
    bm25_synonyms: list[str] = []


class SearchBranch(str, Enum):
    A = "A"
    B = "B"
    C = "C"


class EntryNode(BaseModel):
    node_id: str
    node_type: str
    node_label: str
    score: float
    text_content: str = ""
    document_id: str = ""
    master_node_id: str = ""


class SearchResult(BaseModel):
    entry_nodes: list[EntryNode]
    master_node_ids: list[str] = []
    branch: SearchBranch
    branch_reason: str
    search_meta: dict = {}
