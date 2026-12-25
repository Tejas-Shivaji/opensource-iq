"""Read-only repository intelligence derived from GitHub responses."""

import base64
import binascii
import re
import time
from collections import OrderedDict
from collections.abc import Callable
from threading import Lock
from typing import TypeVar, cast
from urllib.parse import quote, urlencode, urlsplit

from app.integrations.github import (
    GitHubBranchNotFound, GitHubClient, GitHubDocumentTooLarge, GitHubInvalidResponse,
    GitHubRepositoryNotFound,
)
from app.schemas.intelligence import (
    GuideResponse, LanguageShare, LanguagesResponse, ReadmeResponse, RepositoryDocument,
    SetupCategory, SetupInstruction, SetupResponse, TreeEntry, TreeResponse,
)

T = TypeVar("T")
MAX_DOCUMENT_BYTES = 1_000_000
MAX_GUIDES = 5
CACHE_SECONDS = 300
CACHE_ENTRIES = 32


class IntelligenceCache:
    """Bounded process-local cache. Successful results expire after five minutes."""

    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self.clock = clock
        self.entries: OrderedDict[tuple[str, ...], tuple[float, object]] = OrderedDict()
        self.lock = Lock()

    def get(self, key: tuple[str, ...], load: Callable[[], T]) -> T:
        with self.lock:
            entry = self.entries.get(key)
            if entry is not None and entry[0] > self.clock():
                self.entries.move_to_end(key)
                return cast(T, entry[1])
            self.entries.pop(key, None)
        value = load()
        with self.lock:
            self.entries[key] = (self.clock() + CACHE_SECONDS, value)
            self.entries.move_to_end(key)
            while len(self.entries) > CACHE_ENTRIES:
                self.entries.popitem(last=False)
        return value


def _safe_source_url(value: object) -> str:
    if not isinstance(value, str):
        raise GitHubInvalidResponse()
    try:
        parsed = urlsplit(value)
    except ValueError as error:
        raise GitHubInvalidResponse() from error
    if parsed.scheme != "https" or parsed.netloc != "github.com":
        raise GitHubInvalidResponse()
    return value


def _category(heading: str) -> SetupCategory | None:
    text = re.sub(r"[^a-z0-9 ]", " ", heading.lower())
    if re.search(r"\b(tests?|testing|test suite)\b", text):
        return "tests"
    if re.search(r"\b(build|building|compil(?:e|ing|ation))\b", text):
        return "build"
    if re.search(r"\b(prerequisites?|requirements?|dependencies)\b", text):
        return "prerequisites"
    if re.search(r"\b(installation|install|installing|setup|set up|quickstart|quick start)\b", text):
        return "installation"
    return None


def extract_setup(documents: list[RepositoryDocument]) -> tuple[list[SetupInstruction], bool]:
    """Copy sections under explicit headings, preserving their original Markdown."""
    instructions: list[SetupInstruction] = []
    limited = False
    for doc in documents:
        active: SetupCategory | None = None
        level = 0
        lines: list[str] = []
        fence: str | None = None

        def flush() -> None:
            nonlocal limited
            body = "\n".join(lines).strip()
            if active and body:
                if len(instructions) >= 40:
                    limited = True
                else:
                    if len(body) > 12000:
                        limited = True
                    instructions.append(SetupInstruction(
                        category=active, text=body[:12000],
                        source_path=doc.path, source_url=doc.source_url,
                    ))

        for line in doc.content.splitlines():
            fence_match = re.match(r"^\s*(\x60{3,}|~{3,})", line)
            if fence_match:
                marker = fence_match.group(1)
                if fence is None:
                    fence = marker[0]
                elif marker[0] == fence:
                    fence = None
                if active:
                    lines.append(line)
                continue
            heading = None if fence else re.match(r"^(#{1,6})\s+(.+?)\s*#*\s*$", line)
            if heading:
                depth, title = len(heading.group(1)), heading.group(2)
                category = _category(title)
                if category or (active and depth <= level):
                    flush()
                    active, level, lines = category, depth, []
                    continue
            if active:
                lines.append(line)
        flush()
    return instructions, limited


class RepositoryIntelligence:
    def __init__(self, client: GitHubClient, cache: IntelligenceCache | None = None) -> None:
        self.client = client
        self.cache = cache if cache is not None else IntelligenceCache()

    def _key(self, owner: str, repo: str, resource: str) -> tuple[str, ...]:
        return owner.lower(), repo.lower(), resource

    def _branch(self, owner: str, repo: str) -> str:
        return self.cache.get(self._key(owner, repo, "branch"),
                              lambda: self.client.get_public_default_branch(owner, repo))

    def _document(self, owner: str, repo: str, path: str | None) -> RepositoryDocument | None:
        def load() -> RepositoryDocument | None:
            branch = self._branch(owner, repo)
            base = self.client._repository_url(owner, repo)
            endpoint = "/readme" if path is None else "/contents/" + quote(path, safe="/")
            try:
                payload = self.client._request_json(base + endpoint + "?" + urlencode({"ref": branch}))
            except GitHubRepositoryNotFound:
                return None
            if not isinstance(payload, dict):
                raise GitHubInvalidResponse()
            size = payload.get("size")
            if not isinstance(size, int) or isinstance(size, bool) or size < 0:
                raise GitHubInvalidResponse()
            if size > MAX_DOCUMENT_BYTES:
                raise GitHubDocumentTooLarge()
            content, actual_path = payload.get("content"), payload.get("path")
            if payload.get("encoding") != "base64" or not isinstance(content, str) or not isinstance(actual_path, str):
                raise GitHubInvalidResponse()
            try:
                raw = base64.b64decode("".join(content.split()), validate=True)
                if len(raw) != size:
                    raise ValueError("Invalid document size")
                decoded = raw.decode("utf-8")
            except (ValueError, UnicodeDecodeError, binascii.Error) as error:
                raise GitHubInvalidResponse() from error
            return RepositoryDocument(path=actual_path, content=decoded,
                                      source_url=_safe_source_url(payload.get("html_url")))
        return self.cache.get(self._key(owner, repo, "document:" + (path or "<readme>")), load)

    def readme(self, owner: str, repo: str) -> ReadmeResponse:
        return ReadmeResponse(document=self._document(owner, repo, None))

    def tree(self, owner: str, repo: str) -> TreeResponse:
        def load() -> TreeResponse:
            branch = self._branch(owner, repo)
            base = self.client._repository_url(owner, repo)
            try:
                payload = self.client._request_json(base + "/git/trees/" + quote(branch, safe="") + "?recursive=1")
            except GitHubRepositoryNotFound as error:
                raise GitHubBranchNotFound() from error
            if not isinstance(payload, dict) or not isinstance(payload.get("tree"), list) or not isinstance(payload.get("truncated"), bool):
                raise GitHubInvalidResponse()
            entries = []
            web_base = "https://github.com/" + quote(owner, safe="") + "/" + quote(repo, safe="")
            for item in payload["tree"]:
                if not isinstance(item, dict):
                    raise GitHubInvalidResponse()
                path, kind = item.get("path"), item.get("type")
                if not isinstance(path, str) or not path or any(part in ("", ".", "..") for part in path.split("/")):
                    raise GitHubInvalidResponse()
                if kind == "commit":
                    continue
                if kind not in ("tree", "blob"):
                    raise GitHubInvalidResponse()
                route = "tree" if kind == "tree" else "blob"
                url = web_base + "/" + route + "/" + quote(branch, safe="") + "/" + quote(path, safe="/")
                entries.append(TreeEntry(path=path, type=kind, source_url=url))
            return TreeResponse(branch=branch, truncated=payload["truncated"], entries=entries)
        return self.cache.get(self._key(owner, repo, "tree"), load)

    def guides(self, owner: str, repo: str) -> GuideResponse:
        tree = self.tree(owner, repo)
        preferred = ["contributing.md", ".github/contributing.md", "docs/contributing.md"]
        paths = [
            entry.path for entry in tree.entries
            if entry.type == "blob" and re.search(r"(^|/)contributing\.(md|rst|txt)$", entry.path, re.I)
        ]
        paths.sort(key=lambda path: (
            preferred.index(path.lower()) if path.lower() in preferred else len(preferred), path.lower(),
        ))
        documents = []
        for path in paths[:MAX_GUIDES]:
            doc = self._document(owner, repo, path)
            if doc is not None:
                documents.append(doc)
        return GuideResponse(guides=documents, tree_truncated=tree.truncated, results_limited=len(paths) > MAX_GUIDES)

    def languages(self, owner: str, repo: str) -> LanguagesResponse:
        def load() -> LanguagesResponse:
            self._branch(owner, repo)
            payload = self.client._request_json(self.client._repository_url(owner, repo) + "/languages")
            if not isinstance(payload, dict) or any(
                not isinstance(name, str) or not name or not isinstance(size, int)
                or isinstance(size, bool) or size < 0 for name, size in payload.items()
            ):
                raise GitHubInvalidResponse()
            total = sum(payload.values())
            shares = [
                LanguageShare(name=name, bytes=size, percentage=round(size * 100 / total, 2) if total else 0)
                for name, size in sorted(payload.items(), key=lambda item: (-item[1], item[0]))
            ]
            return LanguagesResponse(total_bytes=total, languages=shares)
        return self.cache.get(self._key(owner, repo, "languages"), load)

    def setup(self, owner: str, repo: str) -> SetupResponse:
        readme = self.readme(owner, repo).document
        guides = self.guides(owner, repo)
        documents = ([readme] if readme else []) + guides.guides
        documents = list({doc.path: doc for doc in documents}.values())
        instructions, limited = extract_setup(documents)
        return SetupResponse(instructions=instructions, sources=[doc.path for doc in documents],
                             discovery_limited=guides.tree_truncated or guides.results_limited,
                             extraction_limited=limited)
