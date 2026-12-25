import json
import os
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from pydantic import ValidationError

from app.schemas.issues import RepositoryIssue
from app.schemas.repository import RepositoryOverview

GITHUB_API_BASE_URL = "https://api.github.com"
GITHUB_API_VERSION = "2026-03-10"
ISSUES_PER_PAGE = 100


def is_github_api_url(url: str) -> bool:
    try:
        parsed = urlsplit(url)
        return parsed.scheme == "https" and parsed.netloc == "api.github.com"
    except ValueError:
        return False


class GitHubRedirectHandler(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not is_github_api_url(newurl):
            return None
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def urlopen(request: Request, timeout: float):
    if not is_github_api_url(request.full_url):
        raise GitHubAccessDenied()
    return build_opener(GitHubRedirectHandler()).open(request, timeout=timeout)


class GitHubIntegrationError(Exception):
    """Base exception for errors from the GitHub integration."""


class GitHubRepositoryNotFound(GitHubIntegrationError):
    """The requested repository does not exist or is not publicly accessible."""


class GitHubRateLimitExceeded(GitHubIntegrationError):
    """GitHub refused the request because an API rate limit was reached."""


class GitHubAccessDenied(GitHubIntegrationError):
    """GitHub refused access to the requested repository."""


class GitHubUnavailable(GitHubIntegrationError):
    """GitHub could not be reached."""


class GitHubInvalidResponse(GitHubIntegrationError):
    """GitHub returned a response that did not match the expected schema."""


class GitHubBranchNotFound(GitHubIntegrationError):
    """The repository's default branch could not be read."""


class GitHubDocumentTooLarge(GitHubIntegrationError):
    """A repository document exceeds the supported display size."""


class GitHubClient:
    """Small read-only client for public GitHub repository data."""

    def __init__(self, token: str | None = None, timeout_seconds: float = 8.0) -> None:
        self.token = token
        self.timeout_seconds = timeout_seconds

    @classmethod
    def from_environment(cls) -> "GitHubClient":
        return cls(token=os.getenv("GITHUB_TOKEN") or None)

    def _request_json(self, url: str) -> object:
        request = Request(
            url,
            headers={
                "Accept": "application/vnd.github+json",
                "User-Agent": "OpenSourceIQ/0.1.0",
                "X-GitHub-Api-Version": GITHUB_API_VERSION,
            },
        )
        if self.token:
            request.add_header("Authorization", f"Bearer {self.token}")

        try:
            with urlopen(request, timeout=self.timeout_seconds) as response:
                body = response.read(20_000_001)
                if len(body) > 20_000_000:
                    raise GitHubInvalidResponse("GitHub response exceeds the supported size.")
                return json.loads(body)
        except HTTPError as error:
            remaining = error.headers.get("X-RateLimit-Remaining", "") if error.headers else ""
            retry_after = error.headers.get("Retry-After", "") if error.headers else ""
            if error.code == 404:
                raise GitHubRepositoryNotFound from error
            if error.code == 429 or (error.code == 403 and (remaining == "0" or retry_after)):
                raise GitHubRateLimitExceeded from error
            if error.code == 403:
                raise GitHubAccessDenied from error
            raise GitHubUnavailable from error
        except (URLError, TimeoutError, OSError) as error:
            raise GitHubUnavailable from error
        except (json.JSONDecodeError, UnicodeDecodeError, TypeError) as error:
            raise GitHubInvalidResponse from error

    @staticmethod
    def _repository_url(owner: str, repo: str) -> str:
        owner_path = quote(owner, safe="")
        repo_path = quote(repo, safe="")
        return f"{GITHUB_API_BASE_URL}/repos/{owner_path}/{repo_path}"

    def get_repository(self, owner: str, repo: str) -> RepositoryOverview:
        payload = self._request_json(self._repository_url(owner, repo))
        if isinstance(payload, dict) and payload.get("private") is True:
            raise GitHubAccessDenied()
        try:
            return RepositoryOverview.model_validate(payload)
        except (ValidationError, TypeError) as error:
            raise GitHubInvalidResponse from error

    def get_public_default_branch(self, owner: str, repo: str) -> str:
        payload = self._request_json(self._repository_url(owner, repo))
        if not isinstance(payload, dict) or not isinstance(payload.get("private"), bool):
            raise GitHubInvalidResponse()
        if payload["private"]:
            raise GitHubAccessDenied()
        branch = payload.get("default_branch")
        if not isinstance(branch, str) or not branch:
            raise GitHubBranchNotFound()
        return branch

    def list_open_issues(self, owner: str, repo: str, limit: int = 50) -> list[RepositoryIssue]:
        return self.list_issues(owner, repo, "open", limit)

    def get_issue(self, owner: str, repo: str, number: int) -> RepositoryIssue:
        payload = self._request_json(self._repository_url(owner, repo) + f"/issues/{number}")
        if not isinstance(payload, dict) or "pull_request" in payload:
            raise GitHubInvalidResponse()
        try:
            return RepositoryIssue.model_validate(payload)
        except (ValidationError, TypeError) as error:
            raise GitHubInvalidResponse() from error

    def list_issues(self, owner: str, repo: str, state: str = "open", limit: int = 50) -> list[RepositoryIssue]:
        if state not in ("open", "closed", "all"):
            raise ValueError("Invalid issue state")
        if not 1 <= limit <= 100:
            raise ValueError("limit must be between 1 and 100")

        issues: list[RepositoryIssue] = []
        page = 1
        while len(issues) < limit and page <= 10:
            url = (
                f"{self._repository_url(owner, repo)}/issues"
                f"?state={state}&sort=updated&direction=desc&per_page={ISSUES_PER_PAGE}&page={page}"
            )
            payload = self._request_json(url)
            if not isinstance(payload, list):
                raise GitHubInvalidResponse

            for item in payload:
                if not isinstance(item, dict):
                    raise GitHubInvalidResponse
                if "pull_request" in item or item.get("state") not in ("open", "closed"):
                    continue
                if state != "all" and item.get("state") != state:
                    continue
                try:
                    issues.append(RepositoryIssue.model_validate(item))
                except (ValidationError, TypeError) as error:
                    raise GitHubInvalidResponse from error
                if len(issues) == limit:
                    break

            if len(payload) < ISSUES_PER_PAGE:
                break
            page += 1

        return issues
