"""Unit tests for TerraformRunner.

All tests mock asyncio.create_subprocess_exec so no real terraform binary
or filesystem access is required.
"""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from ralph_ado.terraform_runner import (
    TerraformApplyResult,
    TerraformNotAvailableError,
    TerraformPlanResult,
    TerraformRunner,
    get_terraform_runner,
)

WORKING_DIR = "/fake/infra"


def _make_process(stdout: bytes = b"", stderr: bytes = b"", returncode: int = 0) -> MagicMock:
    """Build a mock asyncio.Process with communicate() returning the given bytes."""
    process = MagicMock()
    process.returncode = returncode
    process.communicate = AsyncMock(return_value=(stdout, stderr))
    return process


@pytest.fixture
def runner() -> TerraformRunner:
    return TerraformRunner(working_dir=WORKING_DIR)


# ---------------------------------------------------------------------------
# Exit code 0: plan with no changes
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_plan_no_changes(runner: TerraformRunner) -> None:
    init_proc = _make_process(stdout=b"Terraform initialized.", returncode=0)
    plan_proc = _make_process(stdout=b"No changes. Infrastructure is up-to-date.", returncode=0)

    with patch("asyncio.create_subprocess_exec", side_effect=[init_proc, plan_proc]):
        result = await runner.run_plan()

    assert isinstance(result, TerraformPlanResult)
    assert result.success is True
    assert result.exit_code == 0
    assert result.has_changes is False
    assert "No changes" in result.stdout


# ---------------------------------------------------------------------------
# Exit code 2: plan has changes
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_plan_has_changes(runner: TerraformRunner) -> None:
    init_proc = _make_process(stdout=b"Terraform initialized.", returncode=0)
    plan_proc = _make_process(
        stdout=b"Plan: 1 to add, 0 to change, 0 to destroy.", returncode=2
    )

    with patch("asyncio.create_subprocess_exec", side_effect=[init_proc, plan_proc]):
        result = await runner.run_plan()

    assert result.success is True
    assert result.exit_code == 2
    assert result.has_changes is True
    assert "Plan: 1 to add" in result.stdout


# ---------------------------------------------------------------------------
# Exit code 1: plan error
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_plan_error(runner: TerraformRunner) -> None:
    init_proc = _make_process(stdout=b"Terraform initialized.", returncode=0)
    plan_proc = _make_process(stderr=b"Error: Invalid reference.", returncode=1)

    with patch("asyncio.create_subprocess_exec", side_effect=[init_proc, plan_proc]):
        result = await runner.run_plan()

    assert result.success is False
    assert result.exit_code == 1
    assert result.has_changes is False
    assert "Invalid reference" in result.stderr


# ---------------------------------------------------------------------------
# Init failure propagates as failed result
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_init_failure_returns_failed_result(runner: TerraformRunner) -> None:
    init_proc = _make_process(stderr=b"Error: Failed to install provider.", returncode=1)

    with patch("asyncio.create_subprocess_exec", return_value=init_proc):
        result = await runner.run_plan()

    assert result.success is False
    assert result.exit_code == 1
    # plan should not have been attempted after init failure
    assert "Failed to install provider" in result.stderr


# ---------------------------------------------------------------------------
# var_file_path is forwarded to plan command
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_var_file_passed_to_plan(runner: TerraformRunner) -> None:
    init_proc = _make_process(stdout=b"initialized", returncode=0)
    plan_proc = _make_process(stdout=b"No changes.", returncode=0)

    captured_calls: list[tuple] = []

    async def fake_exec(*args, **kwargs):
        captured_calls.append(args)
        if "init" in args:
            return init_proc
        return plan_proc

    with patch("asyncio.create_subprocess_exec", side_effect=fake_exec):
        await runner.run_plan(var_file_path="/tmp/test.tfvars")

    # The plan call should include -var-file
    plan_call_args = captured_calls[1]
    assert any("-var-file=/tmp/test.tfvars" in str(a) for a in plan_call_args)


# ---------------------------------------------------------------------------
# Terraform binary not found raises TerraformNotAvailableError
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_terraform_not_available(runner: TerraformRunner) -> None:
    with patch("asyncio.create_subprocess_exec", side_effect=FileNotFoundError("terraform")):
        with pytest.raises(TerraformNotAvailableError):
            await runner.run_plan()


# ---------------------------------------------------------------------------
# get_terraform_runner uses config infra_dir when set
# ---------------------------------------------------------------------------


def test_get_terraform_runner_uses_config(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("ralph_ado.config.settings.infra_dir", "/custom/infra")
    runner_instance = get_terraform_runner()
    assert runner_instance.working_dir == "/custom/infra"


def test_get_terraform_runner_fallback_default(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("ralph_ado.config.settings.infra_dir", "")
    runner_instance = get_terraform_runner()
    # Should end with /infra
    assert runner_instance.working_dir.endswith("/infra") or runner_instance.working_dir.endswith(
        "\\infra"
    )


# ---------------------------------------------------------------------------
# run_apply: success path
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_apply_success(runner: TerraformRunner) -> None:
    init_proc = _make_process(stdout=b"Terraform initialized.", returncode=0)
    apply_proc = _make_process(stdout=b"Apply complete! Resources: 1 added.", returncode=0)

    with patch("asyncio.create_subprocess_exec", side_effect=[init_proc, apply_proc]):
        result = await runner.run_apply()

    assert isinstance(result, TerraformApplyResult)
    assert result.success is True
    assert result.exit_code == 0
    assert "Apply complete" in result.stdout


# ---------------------------------------------------------------------------
# run_apply: apply failure (non-zero exit after successful init)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_apply_failure(runner: TerraformRunner) -> None:
    init_proc = _make_process(stdout=b"Terraform initialized.", returncode=0)
    apply_proc = _make_process(stderr=b"Error: cannot apply.", returncode=1)

    with patch("asyncio.create_subprocess_exec", side_effect=[init_proc, apply_proc]):
        result = await runner.run_apply()

    assert result.success is False
    assert result.exit_code == 1
    assert "cannot apply" in result.stderr


# ---------------------------------------------------------------------------
# run_apply: init failure prevents apply
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_apply_init_failure_prevents_apply(runner: TerraformRunner) -> None:
    init_proc = _make_process(stderr=b"Error: Failed to install provider.", returncode=1)

    call_count = 0

    async def fake_exec(*args, **kwargs):
        nonlocal call_count
        call_count += 1
        return init_proc

    with patch("asyncio.create_subprocess_exec", side_effect=fake_exec):
        result = await runner.run_apply()

    assert result.success is False
    assert call_count == 1  # only init was invoked
    assert "Failed to install provider" in result.stderr


# ---------------------------------------------------------------------------
# run_apply: auto_approve flag forwarded
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_apply_auto_approve_flag(runner: TerraformRunner) -> None:
    init_proc = _make_process(stdout=b"initialized", returncode=0)
    apply_proc = _make_process(stdout=b"Apply complete!", returncode=0)

    captured_calls: list[tuple] = []

    async def fake_exec(*args, **kwargs):
        captured_calls.append(args)
        if "init" in args:
            return init_proc
        return apply_proc

    with patch("asyncio.create_subprocess_exec", side_effect=fake_exec):
        await runner.run_apply(auto_approve=True)

    apply_call_args = captured_calls[1]
    assert "-auto-approve" in apply_call_args


@pytest.mark.asyncio
async def test_apply_no_auto_approve_omits_flag(runner: TerraformRunner) -> None:
    init_proc = _make_process(stdout=b"initialized", returncode=0)
    apply_proc = _make_process(stdout=b"Apply complete!", returncode=0)

    captured_calls: list[tuple] = []

    async def fake_exec(*args, **kwargs):
        captured_calls.append(args)
        if "init" in args:
            return init_proc
        return apply_proc

    with patch("asyncio.create_subprocess_exec", side_effect=fake_exec):
        await runner.run_apply(auto_approve=False)

    apply_call_args = captured_calls[1]
    assert "-auto-approve" not in apply_call_args


# ---------------------------------------------------------------------------
# run_apply: missing binary raises TerraformNotAvailableError
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_apply_terraform_not_available(runner: TerraformRunner) -> None:
    with patch("asyncio.create_subprocess_exec", side_effect=FileNotFoundError("terraform")):
        with pytest.raises(TerraformNotAvailableError):
            await runner.run_apply()


# ---------------------------------------------------------------------------
# run_apply: var_file_path forwarded
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_apply_var_file_passed(runner: TerraformRunner) -> None:
    init_proc = _make_process(stdout=b"initialized", returncode=0)
    apply_proc = _make_process(stdout=b"Apply complete!", returncode=0)

    captured_calls: list[tuple] = []

    async def fake_exec(*args, **kwargs):
        captured_calls.append(args)
        if "init" in args:
            return init_proc
        return apply_proc

    with patch("asyncio.create_subprocess_exec", side_effect=fake_exec):
        await runner.run_apply(var_file_path="/tmp/apply.tfvars")

    apply_call_args = captured_calls[1]
    assert any("-var-file=/tmp/apply.tfvars" in str(a) for a in apply_call_args)


# ---------------------------------------------------------------------------
# run_plan_json: passes -json flag and respects exit codes
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_plan_json_no_changes(runner: TerraformRunner) -> None:
    init_proc = _make_process(stdout=b"initialized", returncode=0)
    plan_proc = _make_process(stdout=b'{"@level":"info","@message":"No changes."}', returncode=0)

    captured_calls: list[tuple] = []

    async def fake_exec(*args, **kwargs):
        captured_calls.append(args)
        if "init" in args:
            return init_proc
        return plan_proc

    with patch("asyncio.create_subprocess_exec", side_effect=fake_exec):
        result = await runner.run_plan_json()

    assert isinstance(result, TerraformPlanResult)
    assert result.success is True
    assert result.has_changes is False
    plan_call_args = captured_calls[1]
    assert "-json" in plan_call_args


@pytest.mark.asyncio
async def test_plan_json_has_changes(runner: TerraformRunner) -> None:
    init_proc = _make_process(stdout=b"initialized", returncode=0)
    plan_proc = _make_process(
        stdout=b'{"@level":"info","@message":"Plan: 1 to add."}', returncode=2
    )

    with patch("asyncio.create_subprocess_exec", side_effect=[init_proc, plan_proc]):
        result = await runner.run_plan_json()

    assert result.success is True
    assert result.has_changes is True
    assert result.exit_code == 2


@pytest.mark.asyncio
async def test_plan_json_error(runner: TerraformRunner) -> None:
    init_proc = _make_process(stdout=b"initialized", returncode=0)
    plan_proc = _make_process(stderr=b"Error: bad config", returncode=1)

    with patch("asyncio.create_subprocess_exec", side_effect=[init_proc, plan_proc]):
        result = await runner.run_plan_json()

    assert result.success is False
    assert result.exit_code == 1


@pytest.mark.asyncio
async def test_plan_json_init_failure(runner: TerraformRunner) -> None:
    init_proc = _make_process(stderr=b"Error: provider init failed", returncode=1)

    with patch("asyncio.create_subprocess_exec", return_value=init_proc):
        result = await runner.run_plan_json()

    assert result.success is False
    assert "provider init failed" in result.stderr


# ---------------------------------------------------------------------------
# run_show_json: calls show -json without init; accepts optional plan file
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_show_json_success(runner: TerraformRunner) -> None:
    show_proc = _make_process(stdout=b'{"format_version":"1.0"}', returncode=0)

    call_count = 0

    async def fake_exec(*args, **kwargs):
        nonlocal call_count
        call_count += 1
        return show_proc

    with patch("asyncio.create_subprocess_exec", side_effect=fake_exec):
        success, stdout, stderr = await runner.run_show_json()

    assert success is True
    assert "format_version" in stdout
    assert call_count == 1  # no init subprocess


@pytest.mark.asyncio
async def test_show_json_failure(runner: TerraformRunner) -> None:
    show_proc = _make_process(stderr=b"Error: state not found", returncode=1)

    with patch("asyncio.create_subprocess_exec", return_value=show_proc):
        success, stdout, stderr = await runner.run_show_json()

    assert success is False
    assert "state not found" in stderr


@pytest.mark.asyncio
async def test_show_json_with_plan_file(runner: TerraformRunner) -> None:
    show_proc = _make_process(stdout=b'{"format_version":"1.0"}', returncode=0)

    captured_calls: list[tuple] = []

    async def fake_exec(*args, **kwargs):
        captured_calls.append(args)
        return show_proc

    with patch("asyncio.create_subprocess_exec", side_effect=fake_exec):
        await runner.run_show_json(plan_file_path="/tmp/myplan.tfplan")

    call_args = captured_calls[0]
    assert "/tmp/myplan.tfplan" in call_args


@pytest.mark.asyncio
async def test_show_json_terraform_not_available(runner: TerraformRunner) -> None:
    with patch("asyncio.create_subprocess_exec", side_effect=FileNotFoundError("terraform")):
        with pytest.raises(TerraformNotAvailableError):
            await runner.run_show_json()
