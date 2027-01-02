from __future__ import annotations

import os
import tempfile
from pathlib import Path
from typing import TYPE_CHECKING

from buvis.pybase.result import CommandResult

from dot.commands.materialize.materialize import CommandMaterialize
from dot.git.service import DotGitService
from dot.hostlinks.rescue import RescuePlan, Resolution, apply_rescue, plan_rescue

if TYPE_CHECKING:
    from buvis.pybase.adapters.shell.shell import ShellAdapter


class CommandPull:
    """Pull dotfiles with host-link rescue and update global mise tools."""

    def __init__(
        self,
        shell: ShellAdapter,
        dotfiles_root: str,
        *,
        git_service: DotGitService | None = None,
    ) -> None:
        """Initialize the pull command.

        Args:
            shell: Shell adapter for git commands.
            dotfiles_root: Path to the dotfiles root directory.
            git_service: Optional pre-initialized git service.
        """
        self._shell = shell
        self._dotfiles_root = dotfiles_root
        self._root = Path(dotfiles_root)
        self.dot_git_service = git_service or DotGitService(shell, dotfiles_root)

    def plan(self) -> RescuePlan:
        """Fetch and plan the rescue.

        Returns:
            RescuePlan describing what needs to happen.
        """
        fetch_err = self.dot_git_service.fetch()
        if fetch_err:
            return RescuePlan(error=f"Fetch failed: {fetch_err}")

        return plan_rescue(self._root, self.dot_git_service)

    def execute(
        self,
        plan: RescuePlan | None = None,
        resolutions: dict[str, Resolution] | None = None,
        passphrase: str | None = None,
        *,
        update_mise: bool = True,
    ) -> CommandResult:
        """Execute the pull with rescue.

        Args:
            plan: Pre-computed rescue plan; computed fresh if None.
            resolutions: Collision resolutions keyed by target.
            passphrase: GPG passphrase for secret reveal.
            update_mise: Apply global mise tool updates after pulling.

        Returns:
            CommandResult with combined info/warnings from rescue, pull, and materialize.
        """
        if plan is None:
            plan = self.plan()

        if plan.error:
            return CommandResult(success=False, error=plan.error)

        # Apply rescue
        rescue_result = apply_rescue(self._root, plan, resolutions)
        if not rescue_result.success:
            return rescue_result

        rescued = plan.moves + plan.duplicates + plan.collisions
        rescued_sources = [e.source for e in rescued]
        # Rescued targets now show as local deletions; divergence must not restore HEAD over them.
        rescued_targets = [e.target for e in rescued + plan.links]

        saved_links: list[tuple[Path, Path]] = []
        try:
            for entry in plan.links:
                target = self._root / entry.target
                directory = Path(tempfile.mkdtemp(prefix=".dot-link-", dir=target.parent))
                backup = directory / "link"
                try:
                    target.rename(backup)
                except OSError:
                    directory.rmdir()
                    raise
                saved_links.append((target, backup))
            pull_result = self.dot_git_service.pull(passphrase=passphrase, exclude=rescued_targets, fetched=True)
        except OSError as exc:
            pull_result = CommandResult(success=False, error=f"could not preserve host link: {exc}")
        finally:
            link_errors = self._restore_links(saved_links)
        if link_errors:
            return CommandResult(
                success=False,
                error="; ".join(filter(None, [pull_result.error, *link_errors])),
                warnings=list(pull_result.warnings),
            )
        if not pull_result.success:
            error = pull_result.error or "Pull failed"
            if rescued_sources:
                error += f"; rescued files are at: {', '.join(rescued_sources)}"
            return CommandResult(success=False, error=error, warnings=list(pull_result.warnings))

        # Materialize links
        mat_result = CommandMaterialize(
            self._shell,
            self._dotfiles_root,
            install_hooks=False,
            git_service=self.dot_git_service,
        ).execute()

        # Merge results
        info = list(rescue_result.info) + list(mat_result.info)
        warnings = [*pull_result.warnings, *rescue_result.warnings, *mat_result.warnings]
        if plan.skipped:
            warnings.append(plan.skipped)

        mise_error = self._update_mise() if update_mise else ""
        if mise_error:
            return CommandResult(
                success=False, error=f"Dotfiles pulled, but mise up failed: {mise_error}", info=info, warnings=warnings
            )

        return CommandResult(
            success=True,
            output=pull_result.output,
            info=info,
            warnings=warnings,
        )

    def _update_mise(self) -> str:
        if (self._root / ".config/mise/config.toml").is_file() and self._shell.is_command_available("mise"):
            error, _ = self._shell.exe("mise up --global --no-prune", self._root)
            return error
        return ""

    @staticmethod
    def _restore_links(saved_links: list[tuple[Path, Path]]) -> list[str]:
        errors: list[str] = []
        for target, backup in saved_links:
            try:
                original = os.readlink(backup)
                if target.is_symlink():
                    current = os.readlink(target)
                    if os.path.normpath(os.path.join(target.parent, current)) != os.path.normpath(
                        os.path.join(target.parent, original)
                    ):
                        raise FileExistsError("a different link appeared during pull")
                else:
                    os.symlink(original, target, target_is_directory=(target.parent / original).is_dir())
                backup.unlink()
                backup.parent.rmdir()
            except OSError as exc:
                errors.append(f"{target}: could not restore link; saved at {backup}: {exc}")
        return errors
