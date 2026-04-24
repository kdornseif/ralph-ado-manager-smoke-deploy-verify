"""Terraform CLI runner for generating plan output from the infra/ directory.

This module provides a TerraformRunner service that shells out to the terraform
CLI using asyncio subprocesses (non-blocking) and returns structured results.
It is deliberately free of FastAPI dependencies so it can be tested in isolation.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from pathlib import Path


class TerraformNotAvailableError(Exception):
    """Raised when the terraform binary is not found on PATH."""


@dataclass
class TerraformPlanResult:
    """Structured result from a terraform plan run."""

    success: bool
    exit_code: int
    stdout: str
    stderr: str
    has_changes: bool


@dataclass
class TerraformApplyResult:
    """Structured result from a terraform apply run."""

    success: bool
    exit_code: int
    stdout: str
    stderr: str


class TerraformRunner:
    """Runs terraform init and plan in a given working directory.

    Parameters
    ----------
    working_dir:
        Path to the directory containing Terraform configuration files
        (typically the repo-root ``infra/`` directory).
    """

    def __init__(self, working_dir: str) -> None:
        self.working_dir = working_dir

    async def run_plan(
        self,
        var_file_path: str | None = None,
        targets: list[str] | None = None,
    ) -> TerraformPlanResult:
        """Run ``terraform init`` then ``terraform plan`` and return the result.

        Parameters
        ----------
        var_file_path:
            Optional path to a ``.tfvars`` file passed via ``-var-file``.
        targets:
            Optional list of resource addresses to scope the plan to.  Each
            address is appended as a ``-target=<addr>`` flag.

        Returns
        -------
        TerraformPlanResult
            Populated with the combined init+plan output and exit code.

        Raises
        ------
        TerraformNotAvailableError
            When the ``terraform`` binary is not found on PATH.
        """
        init_stdout, init_stderr, init_code = await self._run_terraform(
            ["terraform", "init", "-input=false", "-no-color"]
        )
        if init_code != 0:
            return TerraformPlanResult(
                success=False,
                exit_code=init_code,
                stdout=init_stdout,
                stderr=init_stderr,
                has_changes=False,
            )

        plan_args = ["terraform", "plan", "-input=false", "-no-color", "-detailed-exitcode"]
        for addr in targets or []:
            plan_args.append(f"-target={addr}")
        if var_file_path:
            plan_args.append(f"-var-file={var_file_path}")

        plan_stdout, plan_stderr, plan_code = await self._run_terraform(plan_args)

        # terraform plan exit codes:
        #   0 = no changes (success)
        #   2 = changes present (success, non-empty plan)
        #   1 = error
        has_changes = plan_code == 2
        success = plan_code in (0, 2)

        combined_stdout = _join_nonempty(init_stdout, plan_stdout)
        combined_stderr = _join_nonempty(init_stderr, plan_stderr)

        return TerraformPlanResult(
            success=success,
            exit_code=plan_code,
            stdout=combined_stdout,
            stderr=combined_stderr,
            has_changes=has_changes,
        )

    async def run_plan_json(
        self,
        var_file_path: str | None = None,
        targets: list[str] | None = None,
    ) -> TerraformPlanResult:
        """Run ``terraform init`` then ``terraform plan -json`` and return the result.

        Identical to ``run_plan`` but passes ``-json`` so the stdout contains
        newline-delimited JSON log lines (Terraform streaming JSON format) that
        callers can parse for machine-readable drift information.

        Parameters
        ----------
        var_file_path:
            Optional path to a ``.tfvars`` file passed via ``-var-file``.

        Returns
        -------
        TerraformPlanResult
            ``stdout`` contains raw newline-delimited JSON from the plan run.
        """
        init_stdout, init_stderr, init_code = await self._run_terraform(
            ["terraform", "init", "-input=false", "-no-color"]
        )
        if init_code != 0:
            return TerraformPlanResult(
                success=False,
                exit_code=init_code,
                stdout=init_stdout,
                stderr=init_stderr,
                has_changes=False,
            )

        plan_args = [
            "terraform", "plan", "-input=false", "-no-color", "-detailed-exitcode", "-json",
        ]
        for addr in targets or []:
            plan_args.append(f"-target={addr}")
        if var_file_path:
            plan_args.append(f"-var-file={var_file_path}")

        plan_stdout, plan_stderr, plan_code = await self._run_terraform(plan_args)

        has_changes = plan_code == 2
        success = plan_code in (0, 2)

        combined_stdout = _join_nonempty(init_stdout, plan_stdout)
        combined_stderr = _join_nonempty(init_stderr, plan_stderr)

        return TerraformPlanResult(
            success=success,
            exit_code=plan_code,
            stdout=combined_stdout,
            stderr=combined_stderr,
            has_changes=has_changes,
        )

    async def run_apply(
        self,
        var_file_path: str | None = None,
        auto_approve: bool = True,
        targets: list[str] | None = None,
    ) -> TerraformApplyResult:
        """Run ``terraform init`` then ``terraform apply`` and return the result.

        Parameters
        ----------
        var_file_path:
            Optional path to a ``.tfvars`` file passed via ``-var-file``.
        auto_approve:
            When ``True`` (the default), append ``-auto-approve`` so the apply
            runs non-interactively. Set to ``False`` only in contexts where a
            TTY and interactive confirmation are available.
        targets:
            Optional list of resource addresses to scope the apply to.  Each
            address is appended as a ``-target=<addr>`` flag so only those
            resources are planned and applied.

        Returns
        -------
        TerraformApplyResult
            ``success`` is ``True`` only when exit code is 0.

        Raises
        ------
        TerraformNotAvailableError
            When the ``terraform`` binary is not found on PATH.
        """
        init_stdout, init_stderr, init_code = await self._run_terraform(
            ["terraform", "init", "-input=false", "-no-color"]
        )
        if init_code != 0:
            return TerraformApplyResult(
                success=False,
                exit_code=init_code,
                stdout=init_stdout,
                stderr=init_stderr,
            )

        apply_args = ["terraform", "apply", "-input=false", "-no-color"]
        if auto_approve:
            apply_args.append("-auto-approve")
        for addr in targets or []:
            apply_args.append(f"-target={addr}")
        if var_file_path:
            apply_args.append(f"-var-file={var_file_path}")

        apply_stdout, apply_stderr, apply_code = await self._run_terraform(apply_args)

        combined_stdout = _join_nonempty(init_stdout, apply_stdout)
        combined_stderr = _join_nonempty(init_stderr, apply_stderr)

        return TerraformApplyResult(
            success=apply_code == 0,
            exit_code=apply_code,
            stdout=combined_stdout,
            stderr=combined_stderr,
        )

    async def run_import(
        self,
        resource_address: str,
        resource_id: str,
    ) -> TerraformApplyResult:
        """Run ``terraform init`` then ``terraform import`` and return the result.

        Parameters
        ----------
        resource_address:
            The Terraform resource address to import into, e.g.
            ``azuredevops_workitemtype.my_wit``.
        resource_id:
            The remote resource identifier used by the provider, e.g. the ADO
            work-item-type reference name or field reference name.

        Returns
        -------
        TerraformApplyResult
            ``success`` is ``True`` only when exit code is 0.

        Raises
        ------
        TerraformNotAvailableError
            When the ``terraform`` binary is not found on PATH.
        """
        init_stdout, init_stderr, init_code = await self._run_terraform(
            ["terraform", "init", "-input=false", "-no-color"]
        )
        if init_code != 0:
            return TerraformApplyResult(
                success=False,
                exit_code=init_code,
                stdout=init_stdout,
                stderr=init_stderr,
            )

        import_args = [
            "terraform", "import", "-input=false", "-no-color",
            resource_address,
            resource_id,
        ]

        import_stdout, import_stderr, import_code = await self._run_terraform(import_args)

        combined_stdout = _join_nonempty(init_stdout, import_stdout)
        combined_stderr = _join_nonempty(init_stderr, import_stderr)

        return TerraformApplyResult(
            success=import_code == 0,
            exit_code=import_code,
            stdout=combined_stdout,
            stderr=combined_stderr,
        )

    async def run_show_json(
        self,
        plan_file_path: str | None = None,
    ) -> tuple[bool, str, str]:
        """Run ``terraform show -json`` and return ``(success, stdout, stderr)``.

        Does NOT run ``terraform init`` first; this command reads existing state
        or a saved plan file and does not need provider initialization.

        Parameters
        ----------
        plan_file_path:
            Optional path to a saved plan file. When omitted, ``terraform show``
            reads the current state file.

        Returns
        -------
        tuple[bool, str, str]
            ``(success, stdout, stderr)`` where ``success`` is ``True`` when
            the command exits with code 0 and ``stdout`` contains the JSON
            representation of state or the plan.
        """
        show_args = ["terraform", "show", "-json", "-no-color"]
        if plan_file_path:
            show_args.append(plan_file_path)

        stdout, stderr, exit_code = await self._run_terraform(show_args)
        return exit_code == 0, stdout, stderr

    async def _run_terraform(self, args: list[str]) -> tuple[str, str, int]:
        """Execute a terraform command and return (stdout, stderr, exit_code).

        Raises
        ------
        TerraformNotAvailableError
            When the binary is not found on PATH.
        """
        try:
            process = await asyncio.create_subprocess_exec(
                *args,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                cwd=self.working_dir,
            )
        except FileNotFoundError as exc:
            raise TerraformNotAvailableError(
                "terraform binary not found on PATH; install Terraform 1.5+ to use this feature."
            ) from exc

        raw_stdout, raw_stderr = await process.communicate()
        exit_code = process.returncode if process.returncode is not None else 1
        return raw_stdout.decode(errors="replace"), raw_stderr.decode(errors="replace"), exit_code


def _join_nonempty(*parts: str) -> str:
    """Join non-empty strings with a newline separator."""
    return "\n".join(p for p in parts if p)


def _default_infra_dir() -> str:
    """Resolve the default infra/ directory relative to this source file."""
    # Walk up from backend/src/ralph_ado/ -> backend/src/ -> backend/ -> repo root
    return str(Path(__file__).resolve().parent.parent.parent.parent / "infra")


def get_terraform_runner() -> TerraformRunner:
    """Return a TerraformRunner using the configured or auto-detected infra/ directory."""
    from ralph_ado.config import settings  # local import to avoid circular deps at module load

    working_dir = settings.infra_dir or _default_infra_dir()
    return TerraformRunner(working_dir=working_dir)
