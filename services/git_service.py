import re
import subprocess
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlparse

from config import settings


class GitOperationError(Exception):
    """Raised when a Git operation fails."""


@dataclass
class GitResult:
    success: bool
    operation: str
    output: str = ""
    error: str = ""
    return_code: int = 0


class GitService:
    PROTECTED_BRANCHES = {"main", "master", "stable", "production"}
    WORKSPACE_PATTERN = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9._-]{0,63}$")
    SHA_PATTERN = re.compile(r"^[a-fA-F0-9]{40,64}$")

    def __init__(self):
        self.workspace_root = settings.workspace_root.resolve()
        self.workspace_root.mkdir(parents=True, exist_ok=True)

    def _validate_name(self, name: str) -> str:
        if not isinstance(name, str) or not self.WORKSPACE_PATTERN.fullmatch(name):
            raise GitOperationError("Invalid workspace name.")
        return name

    def _validate_repository_url(self, url: str) -> str:
        if not isinstance(url, str) or not url.strip():
            raise GitOperationError("Repository URL cannot be empty.")
        url = url.strip()
        parsed = urlparse(url)
        valid_https = (
            parsed.scheme == "https"
            and parsed.hostname == "github.com"
            and parsed.port is None
            and parsed.username is None
            and parsed.password is None
            and not parsed.query
            and not parsed.fragment
        )
        valid_ssh = re.fullmatch(
            r"git@github\.com:[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+(?:\.git)?",
            url,
        )
        if not (valid_https or valid_ssh):
            raise GitOperationError(
                "Only HTTPS or SSH GitHub repository URLs are allowed."
            )
        return url

    def _workspace_path(self, name: str) -> Path:
        self._validate_name(name)
        path = (self.workspace_root / name).resolve()
        if not path.is_relative_to(self.workspace_root):
            raise GitOperationError("Workspace path is outside the configured root.")
        return path

    def _repository_path(self, name: str) -> Path:
        path = self._workspace_path(name)
        if not path.is_dir():
            raise GitOperationError(f"Repository workspace '{name}' does not exist.")
        if not (path / ".git").exists():
            raise GitOperationError(f"'{name}' is not a valid Git working directory.")
        return path

    
    def _run_git(
        self,
        args: list[str],
        cwd: Path | None = None,
        timeout: int = 120,
    ) -> GitResult:
        command = ["git"]

        if cwd is not None:
            trusted_path = str(Path(cwd).resolve())
            command.extend([
                "-c",
                f"safe.directory={trusted_path}",
            ])

        command.extend(args)

        try:
            process = subprocess.run(
                command,
                cwd=cwd,
                capture_output=True,
                text=True,
                timeout=timeout,
                shell=False,
                check=False,
            )
        except subprocess.TimeoutExpired as exc:
            raise GitOperationError(
                f"Git operation timed out after {timeout} seconds."
            ) from exc
        except FileNotFoundError as exc:
            raise GitOperationError(
                "Git executable not found. Install Git and add it to PATH."
            ) from exc
        except OSError as exc:
            raise GitOperationError(
                f"Unable to execute Git: {exc}"
            ) from exc

        return GitResult(
            success=process.returncode == 0,
            operation="git",
            output="\n".join(
                value for value in (
                    process.stdout.strip(),
                    process.stderr.strip() if process.returncode == 0 else "",
                ) if value
            ),
            error=process.stderr.strip() if process.returncode != 0 else "",
            return_code=process.returncode,
        )

    def _execute(
        self,
        args: list[str],
        cwd: Path | None = None,
        timeout: int = 120,
    ) -> GitResult:
        result = self._run_git(args, cwd, timeout)
        if not result.success:
            raise GitOperationError(
                result.error or result.output or "Git operation failed."
            )
        return result

    def _current_branch(self, path: Path) -> str:
        branch = self._execute(["branch", "--show-current"], cwd=path).output.strip()
        if not branch:
            raise GitOperationError("Repository is in detached HEAD state.")
        return branch

    def _ensure_experiment_branch(self, path: Path) -> str:
        branch = self._current_branch(path)
        if branch.lower() in self.PROTECTED_BRANCHES:
            raise GitOperationError(
                f"Operation blocked on protected branch '{branch}'."
            )
        return branch

    def clone_repository(self, repository_url: str, workspace_name: str) -> GitResult:
        repository_url = self._validate_repository_url(repository_url)
        destination = self._workspace_path(workspace_name)
        if destination.exists():
            raise GitOperationError(f"Workspace '{workspace_name}' already exists.")
        return self._execute(
            ["clone", "--", repository_url, str(destination)],
            timeout=600,
        )

    def fetch(self, repository_name: str) -> GitResult:
        path = self._repository_path(repository_name)
        return self._execute(["fetch", "--prune", "origin"], cwd=path, timeout=300)

    def status(self, workspace_name: str) -> GitResult:
        path = self._repository_path(workspace_name)
        return self._execute(["status", "--short", "--branch"], cwd=path)

    def get_current_commit(self, workspace_name: str) -> GitResult:
        path = self._repository_path(workspace_name)
        return self._execute(["rev-parse", "HEAD"], cwd=path)

    def get_remote_url(self, repository_name: str) -> str:
        path = self._repository_path(repository_name)
        return self._execute(["remote", "get-url", "origin"], cwd=path).output.strip()

    def ensure_commit_available(self, repository_name: str, commit_sha: str) -> None:
        if not isinstance(commit_sha, str) or not self.SHA_PATTERN.fullmatch(commit_sha):
            raise GitOperationError("Invalid commit SHA.")
        path = self._repository_path(repository_name)
        check = self._run_git(
            ["cat-file", "-e", f"{commit_sha}^{{commit}}"], cwd=path
        )
        if check.success:
            return
        fetch = self._run_git(
            ["fetch", "--no-tags", "origin", commit_sha], cwd=path, timeout=300
        )
        if not fetch.success:
            raise GitOperationError(
                fetch.error or f"Could not fetch baseline commit {commit_sha}."
            )
        check = self._run_git(
            ["cat-file", "-e", f"{commit_sha}^{{commit}}"], cwd=path
        )
        if not check.success:
            raise GitOperationError(
                f"Baseline commit {commit_sha} is unavailable locally."
            )

    def create_worktree(
        self,
        repository_name: str,
        worktree_name: str,
        branch_name: str,
        base_ref: str,
    ) -> GitResult:
        repository = self._repository_path(repository_name)
        self._validate_name(worktree_name)
        worktree_path = self._workspace_path(worktree_name)
        if worktree_path.exists():
            raise GitOperationError(f"Worktree '{worktree_name}' already exists.")
        if not isinstance(branch_name, str) or not branch_name.strip():
            raise GitOperationError("Branch name cannot be empty.")
        if branch_name.strip().lower() in self.PROTECTED_BRANCHES:
            raise GitOperationError(
                "Cannot create an experiment worktree on a protected branch name."
            )
        if not isinstance(base_ref, str) or not base_ref.strip() or base_ref.startswith("-"):
            raise GitOperationError("Invalid base reference.")
        self._execute(["check-ref-format", "--branch", branch_name], cwd=repository)
        self._execute(
            ["rev-parse", "--verify", "--end-of-options", f"{base_ref}^{{commit}}"],
            cwd=repository,
        )
        return self._execute(
            ["worktree", "add", "-b", branch_name, str(worktree_path), base_ref],
            cwd=repository,
            timeout=300,
        )

    def list_branches(self, repository_name: str, include_remote: bool = True) -> GitResult:
        path = self._repository_path(repository_name)
        args = ["branch", "--format=%(refname:short)"]
        if include_remote:
            args.insert(1, "--all")
        return self._execute(args, cwd=path)

    def get_worktree_inventory(self, repository_name: str) -> dict:
        repository = self._repository_path(repository_name)
        raw = self._execute(
            ["worktree", "list", "--porcelain"], cwd=repository
        ).output
        entries = []
        current = {}

        def flush():
            nonlocal current
            if current:
                entries.append(current)
                current = {}

        for line in raw.splitlines():
            if not line.strip():
                flush()
                continue
            key, _, value = line.partition(" ")
            if key == "worktree":
                current["path"] = value
            elif key == "HEAD":
                current["head"] = value
            elif key == "branch":
                current["branch"] = value.removeprefix("refs/heads/")
            elif key == "detached":
                current["detached"] = True
            elif key == "bare":
                current["bare"] = True
            elif key == "locked":
                current["locked"] = value or True
            elif key == "prunable":
                current["prunable"] = value or True
        flush()

        repository_resolved = repository.resolve()
        for item in entries:
            item_path = Path(item.get("path", "")).resolve()
            item["is_main_repository"] = item_path == repository_resolved
            item.setdefault("detached", False)
            item.setdefault("bare", False)
            item.setdefault("locked", False)
            item.setdefault("prunable", False)

        return {"repository_workspace": repository_name, "count": len(entries), "worktrees": entries}

    def remove_worktree(self, repository_name: str, worktree_name: str) -> GitResult:
        repository = self._repository_path(repository_name)
        target = self._workspace_path(worktree_name)
        if target == repository.resolve():
            raise GitOperationError("Refusing to remove the primary repository workspace.")
        if not target.is_dir():
            raise GitOperationError(f"Worktree '{worktree_name}' does not exist.")

        inventory = self.get_worktree_inventory(repository_name)["worktrees"]
        target_resolved = target.resolve()
        match = next(
            (item for item in inventory
             if Path(item.get("path", "")).resolve() == target_resolved),
            None,
        )
        if match is None or match.get("is_main_repository"):
            raise GitOperationError(
                "The requested directory is not a registered linked worktree of this repository."
            )
        if match.get("locked"):
            raise GitOperationError("Cannot remove a locked Git worktree.")
        if match.get("prunable"):
            raise GitOperationError(
                "Git reports this worktree as prunable; inspect it before cleanup."
            )

        dirty = self._execute(
            ["status", "--porcelain", "--untracked-files=all"], cwd=target
        ).output
        if dirty.strip():
            raise GitOperationError(
                "Worktree contains uncommitted or untracked changes. Cleanup refused."
            )

        return self._execute(
            ["worktree", "remove", "--", str(target)],
            cwd=repository,
            timeout=300,
        )

    def commit(self, workspace_name: str, message: str) -> GitResult:
        path = self._repository_path(workspace_name)
        self._ensure_experiment_branch(path)
        if not isinstance(message, str) or not message.strip():
            raise GitOperationError("Commit message cannot be empty.")
        self._execute(["add", "--all"], cwd=path)
        return self._execute(["commit", "-m", message], cwd=path, timeout=300)

    def push(self, workspace_name: str) -> GitResult:
        path = self._repository_path(workspace_name)
        branch = self._ensure_experiment_branch(path)
        return self._execute(
            ["push", "--set-upstream", "origin", branch],
            cwd=path,
            timeout=300,
        )


git_service = GitService()
