
import json
import os
import re
import tempfile

from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

from config import settings
from services.git_service import GitService, GitOperationError
from services.github_service import GitHubService, GitHubOperationError


class BaselineService:
    WORKTREE_NAME_PATTERN = re.compile(
        r"^[a-zA-Z0-9][a-zA-Z0-9._-]{0,63}$"
    )

    def __init__(self):
        self.git_service = GitService()
        self.github_service = GitHubService()

        self.workspace_root = settings.workspace_root
        self.manifest_root = self.workspace_root / "baselines"

    # --------------------------------------------------
    # Validation
    # --------------------------------------------------

    def _validate_worktree_name(self, name: str) -> str:
        name = name.strip()

        if not self.WORKTREE_NAME_PATTERN.fullmatch(name):
            raise GitHubOperationError(
                "Invalid worktree name. Use 1-64 letters, numbers, "
                "dots, underscores, or hyphens."
            )

        return name

    # --------------------------------------------------
    # Repository Verification
    # --------------------------------------------------

    def _normalize_github_repository(
        self,
        remote_url: str,
    ) -> str:
        remote_url = remote_url.strip()

        if remote_url.startswith("git@github.com:"):
            path = remote_url.split(":", 1)[1]

        else:
            parsed = urlparse(remote_url)

            if parsed.hostname != "github.com":
                raise GitHubOperationError(
                    "The local repository origin is not hosted on github.com."
                )

            if parsed.scheme not in ("https", "ssh"):
                raise GitHubOperationError(
                    "Unsupported GitHub remote URL scheme."
                )

            path = parsed.path.lstrip("/")

        path = path.removesuffix(".git").strip("/")
        parts = path.split("/")

        if len(parts) != 2 or not all(parts):
            raise GitHubOperationError(
                "Could not identify the GitHub repository from origin."
            )

        return f"{parts[0]}/{parts[1]}".lower()

    # --------------------------------------------------
    # Manifest Persistence
    # --------------------------------------------------

    def _write_manifest(
        self,
        manifest_path: Path,
        manifest: dict,
    ) -> None:
        self.manifest_root.mkdir(
            parents=True,
            exist_ok=True,
        )

        temporary_path = None

        try:
            with tempfile.NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                suffix=".tmp",
                prefix="baseline-",
                dir=self.manifest_root,
                delete=False,
            ) as temporary_file:

                temporary_path = Path(temporary_file.name)

                json.dump(
                    manifest,
                    temporary_file,
                    indent=4,
                    ensure_ascii=False,
                )

                temporary_file.write("\n")
                temporary_file.flush()
                os.fsync(temporary_file.fileno())

            os.replace(
                temporary_path,
                manifest_path,
            )

        finally:
            if (
                temporary_path is not None
                and temporary_path.exists()
            ):
                temporary_path.unlink()

    # --------------------------------------------------
    # Baseline Workflow
    # --------------------------------------------------

    def create_baseline_worktree(
        self,
        repository: str,
        repository_workspace: str,
        ref: str,
        worktree_name: str,
        branch_name: str,
    ) -> dict:

        worktree_name = self._validate_worktree_name(
            worktree_name
        )

        manifest_path = (
            self.manifest_root / f"{worktree_name}.json"
        )

        if manifest_path.exists():
            raise GitHubOperationError(
                f"A baseline manifest already exists for "
                f"worktree '{worktree_name}'."
            )

        # 1. Verify the local repository origin.

        remote_url = self.git_service.get_remote_url(
            repository_workspace
        )

        local_repository = self._normalize_github_repository(
            remote_url
        )

        requested_repository = repository.strip().lower()

        if local_repository != requested_repository:
            raise GitHubOperationError(
                "Repository mismatch: requested "
                f"'{repository}', but local workspace points to "
                f"'{local_repository}'."
            )

        # 2. Resolve the selected GitHub reference to an immutable SHA.

        resolved = self.github_service.resolve_ref(
            repository,
            ref,
        )

        commit_sha = resolved.output["commit_sha"]

        # 3. Ensure the resolved commit exists in the local clone.

        self.git_service.ensure_commit_available(
            repository_workspace,
            commit_sha,
        )

        # 4. Create the isolated worktree from the exact commit SHA.

        worktree_result = self.git_service.create_worktree(
            repository_name=repository_workspace,
            worktree_name=worktree_name,
            branch_name=branch_name,
            base_ref=commit_sha,
        )

        if not worktree_result.success:
            raise GitOperationError(
                worktree_result.error
                or "Failed to create baseline worktree."
            )

        # 5. Build the baseline manifest.

        created_at = datetime.now(timezone.utc).isoformat()

        worktree_path = (
            self.workspace_root / worktree_name
        ).resolve()

        manifest = {
            "manifest_version": 1,
            "status": "created",
            "repository": repository,
            "repository_workspace": repository_workspace,
            "requested_ref": ref,
            "commit_sha": commit_sha,
            "worktree_name": worktree_name,
            "branch_name": branch_name,
            "worktree_path": str(worktree_path),
            "created_at": created_at,
        }

        # 6. Persist the manifest atomically.

        self._write_manifest(
            manifest_path,
            manifest,
        )

        return {
            "success": True,
            "manifest": manifest,
            "manifest_path": str(manifest_path),
            "git_output": worktree_result.output,
        }
