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
    WORKTREE_NAME_PATTERN = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9._-]{0,63}$")

    def __init__(self):
        self.git_service = GitService()
        self.github_service = GitHubService()
        self.workspace_root = settings.workspace_root.resolve()
        self.manifest_root = self.workspace_root / "baselines"
        self.task_manifest_root = self.workspace_root / "tasks"

    def _validate_worktree_name(self, name: str) -> str:
        if not isinstance(name, str):
            raise GitHubOperationError("Invalid worktree name.")
        name = name.strip()
        if not self.WORKTREE_NAME_PATTERN.fullmatch(name):
            raise GitHubOperationError(
                "Invalid worktree name. Use 1-64 letters, numbers, dots, "
                "underscores, or hyphens."
            )
        return name

    def _manifest_path(self, worktree_name: str) -> Path:
        name = self._validate_worktree_name(worktree_name)
        path = (self.manifest_root / f"{name}.json").resolve()
        if not path.is_relative_to(self.manifest_root.resolve()):
            raise GitHubOperationError("Manifest path is outside the manifest directory.")
        return path

    def _read_manifest(self, worktree_name: str) -> dict:
        path = self._manifest_path(worktree_name)
        if not path.is_file():
            raise GitHubOperationError(f"Baseline manifest not found: '{worktree_name}'.")
        try:
            with path.open("r", encoding="utf-8") as file:
                manifest = json.load(file)
        except (OSError, json.JSONDecodeError) as exc:
            raise GitHubOperationError(f"Could not read baseline manifest: {exc}") from exc
        if not isinstance(manifest, dict):
            raise GitHubOperationError("Invalid baseline manifest format.")
        required = (
            "status", "repository", "repository_workspace", "requested_ref",
            "commit_sha", "worktree_name", "branch_name", "worktree_path",
            "created_at",
        )
        missing = [field for field in required if not manifest.get(field)]
        if missing:
            raise GitHubOperationError(
                f"Baseline manifest is missing required fields: {', '.join(missing)}"
            )
        if manifest["worktree_name"] != worktree_name:
            raise GitHubOperationError("Manifest worktree name does not match its filename.")
        if manifest["status"] != "created":
            raise GitHubOperationError("Baseline manifest is not in the created state.")
        if not re.fullmatch(r"[a-fA-F0-9]{40,64}", str(manifest["commit_sha"])):
            raise GitHubOperationError("Baseline manifest contains an invalid commit SHA.")
        return manifest

    def _normalize_github_repository(self, remote_url: str) -> str:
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
                raise GitHubOperationError("Unsupported GitHub remote URL scheme.")
            path = parsed.path.lstrip("/")
        path = path.removesuffix(".git").strip("/")
        parts = path.split("/")
        if len(parts) != 2 or not all(parts):
            raise GitHubOperationError(
                "Could not identify the GitHub repository from origin."
            )
        return f"{parts[0]}/{parts[1]}".lower()

    def _task_manifest_path(self, task_worktree_name: str) -> Path:
        name = self._validate_worktree_name(task_worktree_name)
        path = (self.task_manifest_root / f"{name}.json").resolve()
        if not path.is_relative_to(self.task_manifest_root.resolve()):
            raise GitHubOperationError("Task manifest path is outside its directory.")
        return path

    def _write_manifest(self, manifest_path: Path, manifest: dict) -> None:
        manifest_path.parent.mkdir(parents=True, exist_ok=True)
        temporary_path = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                suffix=".tmp",
                prefix="baseline-",
                dir=manifest_path.parent,
                delete=False,
            ) as temporary_file:
                temporary_path = Path(temporary_file.name)
                json.dump(manifest, temporary_file, indent=4, ensure_ascii=False)
                temporary_file.write("\n")
                temporary_file.flush()
                os.fsync(temporary_file.fileno())
            os.replace(temporary_path, manifest_path)
        finally:
            if temporary_path is not None and temporary_path.exists():
                temporary_path.unlink()

    def create_baseline_worktree(
        self,
        repository: str,
        repository_workspace: str,
        ref: str,
        worktree_name: str,
        branch_name: str,
    ) -> dict:
        worktree_name = self._validate_worktree_name(worktree_name)
        manifest_path = self._manifest_path(worktree_name)
        if manifest_path.exists():
            raise GitHubOperationError(
                f"A baseline manifest already exists for worktree '{worktree_name}'."
            )

        remote_url = self.git_service.get_remote_url(repository_workspace)
        local_repository = self._normalize_github_repository(remote_url)
        requested_repository = repository.strip().lower()
        if local_repository != requested_repository:
            raise GitHubOperationError(
                f"Repository mismatch: requested '{repository}', but local workspace "
                f"points to '{local_repository}'."
            )

        resolved = self.github_service.resolve_ref(repository, ref)
        commit_sha = resolved.output["commit_sha"]
        self.git_service.ensure_commit_available(repository_workspace, commit_sha)

        worktree_result = self.git_service.create_worktree(
            repository_name=repository_workspace,
            worktree_name=worktree_name,
            branch_name=branch_name,
            base_ref=commit_sha,
        )

        worktree_path = (self.workspace_root / worktree_name).resolve()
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
            "created_at": datetime.now(timezone.utc).isoformat(),
        }

        try:
            self._write_manifest(manifest_path, manifest)
        except Exception:
            # Roll back the worktree if its registration cannot be persisted.
            try:
                self.git_service.remove_worktree(repository_workspace, worktree_name)
            except GitOperationError:
                pass
            raise

        return {
            "success": True,
            "manifest": manifest,
            "manifest_path": str(manifest_path),
            "git_output": worktree_result.output,
        }

    def get_baseline(self, worktree_name: str) -> dict:
        manifest = self._read_manifest(worktree_name)
        return {"success": True, "baseline": manifest}

    def verify_baseline(self, worktree_name: str) -> dict:
        worktree_name = self._validate_worktree_name(worktree_name)
        manifest = self._read_manifest(worktree_name)

        expected_path = (self.workspace_root / worktree_name).resolve()
        recorded_path = Path(manifest["worktree_path"]).resolve()
        if recorded_path != expected_path:
            raise GitHubOperationError(
                "Manifest worktree path does not match the expected location."
            )
        if not expected_path.is_dir():
            raise GitHubOperationError("Baseline worktree directory does not exist.")

        current_commit = self.git_service.get_current_commit(worktree_name)
        actual_commit = current_commit.output.strip()
        status = self.git_service.status(worktree_name)
        status_lines = status.output.splitlines()
        if not status_lines or not status_lines[0].startswith("## "):
            raise GitHubOperationError("Could not determine the current Git branch.")

        branch_line = status_lines[0][3:]
        actual_branch = branch_line.split("...", 1)[0].strip()
        if actual_branch == "HEAD (no branch)":
            actual_branch = ""
        checks = {
            "worktree_exists": True,
            "commit_matches": actual_commit.lower() == manifest["commit_sha"].lower(),
            "branch_matches": actual_branch == manifest["branch_name"],
            "working_tree_clean": len(status_lines) == 1,
        }
        return {
            "success": all(checks.values()),
            "worktree_name": worktree_name,
            "expected_commit": manifest["commit_sha"].lower(),
            "actual_commit": actual_commit,
            "expected_branch": manifest["branch_name"],
            "actual_branch": actual_branch,
            "checks": checks,
        }

    def verify_all_baselines(self) -> dict:
        self.manifest_root.mkdir(parents=True, exist_ok=True)
        results = []
        for manifest_path in sorted(self.manifest_root.glob("*.json")):
            name = manifest_path.stem
            try:
                result = self.verify_baseline(name)
                results.append(result)
            except (GitHubOperationError, GitOperationError) as exc:
                results.append({
                    "success": False,
                    "worktree_name": name,
                    "error": str(exc),
                })
        return {
            "success": all(item["success"] for item in results),
            "count": len(results),
            "verified": sum(1 for item in results if item["success"]),
            "failed": sum(1 for item in results if not item["success"]),
            "results": results,
        }

    def list_baselines(self) -> dict:
        self.manifest_root.mkdir(parents=True, exist_ok=True)
        baselines = []
        errors = []
        for manifest_path in sorted(self.manifest_root.glob("*.json")):
            try:
                manifest = self._read_manifest(manifest_path.stem)
                baselines.append({
                    "worktree_name": manifest["worktree_name"],
                    "repository": manifest["repository"],
                    "repository_workspace": manifest["repository_workspace"],
                    "requested_ref": manifest["requested_ref"],
                    "commit_sha": manifest["commit_sha"],
                    "branch_name": manifest["branch_name"],
                    "status": manifest["status"],
                    "created_at": manifest["created_at"],
                })
            except GitHubOperationError as exc:
                errors.append({"manifest": manifest_path.name, "error": str(exc)})
        return {
            "success": len(errors) == 0,
            "count": len(baselines),
            "baselines": baselines,
            "errors": errors,
        }

    def delete_baseline(self, worktree_name: str) -> dict:
        worktree_name = self._validate_worktree_name(worktree_name)
        manifest = self._read_manifest(worktree_name)
        expected_path = (self.workspace_root / worktree_name).resolve()
        recorded_path = Path(manifest["worktree_path"]).resolve()
        if recorded_path != expected_path:
            raise GitHubOperationError(
                "Manifest worktree path does not match the expected location."
            )

        # remove_worktree refuses dirty, locked, unknown, or primary worktrees.
        removal = self.git_service.remove_worktree(
            manifest["repository_workspace"], worktree_name
        )
        manifest_path = self._manifest_path(worktree_name)
        manifest_path.unlink(missing_ok=True)
        return {
            "success": True,
            "worktree_name": worktree_name,
            "manifest_deleted": True,
            "branch_preserved": True,
            "git_output": removal.output,
        }

    def create_task_worktree(
        self,
        baseline_worktree_name: str,
        task_worktree_name: str,
        branch_name: str,
    ) -> dict:
        baseline_name = self._validate_worktree_name(baseline_worktree_name)
        task_name = self._validate_worktree_name(task_worktree_name)
        if task_name == baseline_name:
            raise GitHubOperationError("Task worktree must have a different name.")
        baseline = self._read_manifest(baseline_name)
        verification = self.verify_baseline(baseline_name)
        if not verification["success"]:
            raise GitHubOperationError(
                "Baseline verification failed. Task worktree creation refused."
            )
        task_manifest_path = self._task_manifest_path(task_name)
        if task_manifest_path.exists():
            raise GitHubOperationError(
                f"A task worktree registration already exists for '{task_name}'."
            )
        result = self.git_service.create_worktree(
            repository_name=baseline["repository_workspace"],
            worktree_name=task_name,
            branch_name=branch_name,
            base_ref=baseline["commit_sha"],
        )
        task_manifest = {
            "manifest_version": 1,
            "status": "created",
            "baseline_worktree_name": baseline_name,
            "repository_workspace": baseline["repository_workspace"],
            "task_worktree_name": task_name,
            "branch_name": branch_name,
            "base_commit": baseline["commit_sha"],
            "worktree_path": str((self.workspace_root / task_name).resolve()),
            "created_at": datetime.now(timezone.utc).isoformat(),
        }
        try:
            self._write_manifest(task_manifest_path, task_manifest)
        except Exception:
            try:
                self.git_service.remove_worktree(
                    baseline["repository_workspace"], task_name
                )
            except GitOperationError:
                pass
            raise
        return {
            "success": True,
            "task": task_manifest,
            "manifest_path": str(task_manifest_path),
            "git_output": result.output,
        }

    def cleanup_task_worktree(
        self,
        repository_workspace: str,
        task_worktree_name: str,
    ) -> dict:
        task_name = self._validate_worktree_name(task_worktree_name)
        task_manifest_path = self._task_manifest_path(task_name)
        if not task_manifest_path.is_file():
            raise GitHubOperationError(
                f"Task worktree registration not found: '{task_name}'."
            )
        try:
            with task_manifest_path.open("r", encoding="utf-8") as file:
                task_manifest = json.load(file)
        except (OSError, json.JSONDecodeError) as exc:
            raise GitHubOperationError(
                f"Could not read task worktree manifest: {exc}"
            ) from exc
        if not isinstance(task_manifest, dict):
            raise GitHubOperationError("Invalid task worktree manifest.")
        if task_manifest.get("task_worktree_name") != task_name:
            raise GitHubOperationError("Task manifest name does not match the request.")
        if task_manifest.get("repository_workspace") != repository_workspace:
            raise GitHubOperationError(
                "Repository workspace does not match the task manifest."
            )
        expected_path = (self.workspace_root / task_name).resolve()
        recorded_path = Path(task_manifest.get("worktree_path", "")).resolve()
        if recorded_path != expected_path:
            raise GitHubOperationError(
                "Task manifest path does not match the expected location."
            )
        result = self.git_service.remove_worktree(repository_workspace, task_name)
        task_manifest_path.unlink()
        return {
            "success": True,
            "task_worktree_name": task_name,
            "manifest_deleted": True,
            "branch_preserved": True,
            "git_output": result.output,
        }

