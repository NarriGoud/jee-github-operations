
import json
import re
import subprocess
from dataclasses import dataclass
from typing import Any
from urllib.parse import quote


class GitHubOperationError(Exception):
    """Raised when a GitHub CLI operation fails."""


@dataclass
class GitHubResult:
    success: bool
    output: Any = None
    error: str = ""


class GitHubService:
    REPO_PATTERN = re.compile(
        r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$"
    )

    SHA_PATTERN = re.compile(r"^[a-fA-F0-9]{40,64}$")

    def __init__(self, timeout: int = 30):
        self.timeout = timeout

    def _run_gh(self, args: list[str]) -> str:
        try:
            process = subprocess.run(
                ["gh", *args],
                capture_output=True,
                text=True,
                timeout=self.timeout,
                shell=False,
            )
        except FileNotFoundError as exc:
            raise GitHubOperationError(
                "GitHub CLI (gh) is not installed or not available in PATH."
            ) from exc
        except subprocess.TimeoutExpired as exc:
            raise GitHubOperationError(
                f"GitHub CLI operation timed out after {self.timeout} seconds."
            ) from exc

        if process.returncode != 0:
            error = process.stderr.strip() or "GitHub CLI operation failed."
            raise GitHubOperationError(error)

        return process.stdout.strip()

    def _validate_repo(self, repository: str) -> str:
        repository = repository.strip()

        if not self.REPO_PATTERN.fullmatch(repository):
            raise GitHubOperationError(
                "Repository must use the owner/repository format."
            )

        return repository

    def _validate_ref(self, ref: str) -> str:
        ref = ref.strip()

        if (
            not ref
            or ref.startswith("-")
            or any(char.isspace() for char in ref)
            or any(ord(char) < 32 for char in ref)
        ):
            raise GitHubOperationError("Invalid Git reference.")

        return ref

    def check_authentication(self) -> GitHubResult:
        output = self._run_gh([
            "auth", "status", "--hostname", "github.com"
        ])

        return GitHubResult(
            success=True,
            output=output,
        )

    def get_repository(self, repository: str) -> GitHubResult:
        repository = self._validate_repo(repository)

        output = self._run_gh([
            "repo",
            "view",
            repository,
            "--json",
            "nameWithOwner,description,url,visibility,defaultBranchRef",
        ])

        try:
            data = json.loads(output)
        except json.JSONDecodeError as exc:
            raise GitHubOperationError(
                "Could not parse repository metadata."
            ) from exc

        return GitHubResult(success=True, output=data)

    
    def list_releases(self, repository: str) -> GitHubResult:
        repository = self._validate_repo(repository)

        output = self._run_gh([
            "release",
            "list",
            "--repo",
            repository,
            "--limit",
            "100",
            "--json",
            "tagName,name,isDraft,isPrerelease,publishedAt,isImmutable,isLatest,createdAt",
        ])

        try:
            releases = json.loads(output)
        except json.JSONDecodeError as exc:
            raise GitHubOperationError(
                "Could not parse release information."
            ) from exc

        return GitHubResult(success=True, output=releases)


    def list_tags(self, repository: str) -> GitHubResult:
        repository = self._validate_repo(repository)

        output = self._run_gh([
            "api",
            f"repos/{repository}/tags",
            "--paginate",
            "--jq",
            ".[] | {name: .name, commit_sha: .commit.sha}",
        ])

        tags = []

        try:
            for line in output.splitlines():
                if line.strip():
                    tags.append(json.loads(line))
        except json.JSONDecodeError as exc:
            raise GitHubOperationError(
                "Could not parse repository tag information."
            ) from exc

        return GitHubResult(success=True, output=tags)


    def resolve_ref(
        self,
        repository: str,
        ref: str,
    ) -> GitHubResult:
        """
        Resolve an explicitly selected branch, tag, or commit
        to an immutable commit SHA.
        """
        repository = self._validate_repo(repository)
        ref = self._validate_ref(ref)

        encoded_ref = quote(ref, safe="")

        output = self._run_gh([
            "api",
            f"repos/{repository}/commits/{encoded_ref}",
            "--jq",
            ".sha",
        ])

        sha = output.strip()

        if not self.SHA_PATTERN.fullmatch(sha):
            raise GitHubOperationError(
                f"Could not resolve '{ref}' to a commit SHA."
            )

        return GitHubResult(
            success=True,
            output={
                "repository": repository,
                "requested_ref": ref,
                "commit_sha": sha.lower(),
            },
        )

