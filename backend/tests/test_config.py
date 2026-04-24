import json
from pathlib import Path

from ralph_ado.config import settings


def test_llm_model_reads_project_dev_model():
    # ralph/settings.json in repo root should define devModel
    repo_root = Path(__file__).resolve().parent.parent.parent
    proj_settings = repo_root / "ralph" / "settings.json"
    assert proj_settings.exists(), "ralph/settings.json must exist in the repo for this test"
    with open(proj_settings, encoding="utf-8") as f:
        data = json.load(f)
    dev_model = data.get("devModel")
    assert dev_model, "devModel must be present in ralph/settings.json"
    assert settings.llm_model == dev_model
