from typing import Literal

from pydantic import BaseModel, Field


class RepositoryDocument(BaseModel):
    path: str
    content: str
    source_url: str


class ReadmeResponse(BaseModel):
    document: RepositoryDocument | None


class GuideResponse(BaseModel):
    guides: list[RepositoryDocument]
    tree_truncated: bool
    results_limited: bool


class TreeEntry(BaseModel):
    path: str
    type: Literal["tree", "blob"]
    source_url: str


class TreeResponse(BaseModel):
    branch: str
    truncated: bool
    entries: list[TreeEntry]


class LanguageShare(BaseModel):
    name: str
    bytes: int = Field(ge=0)
    percentage: float = Field(ge=0, le=100)


class LanguagesResponse(BaseModel):
    total_bytes: int = Field(ge=0)
    languages: list[LanguageShare]


SetupCategory = Literal["prerequisites", "installation", "build", "tests"]


class SetupInstruction(BaseModel):
    category: SetupCategory
    text: str
    source_path: str
    source_url: str


class SetupResponse(BaseModel):
    instructions: list[SetupInstruction]
    sources: list[str]
    discovery_limited: bool
    extraction_limited: bool
