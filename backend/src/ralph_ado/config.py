import os

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # Read only from environment by default; ignore extra fields
    # Explicitly disable env_file to avoid implicit .env loading in production
    model_config = SettingsConfigDict(extra="ignore", env_file=None)

    # Core configuration (defaults are empty for safety)
    ado_org_url: str = ""
    ado_pat: str = ""
    llm_api_key: str = ""
    llm_base_url: str = ""
    # Default model attempts to read ralph/settings.json devModel if present
    llm_model: str = "gpt-4o-mini"
    cors_origins: list[str] = ["http://localhost:5173", "http://localhost:3000"]
    database_url: str = "sqlite+aiosqlite:///./ralph_ado.db"
    # Path to the infra/ Terraform directory. Override via INFRA_DIR env var.
    infra_dir: str = ""
    # ADO Git repository used for IaC PR generation (all three required to enable the feature).
    iac_git_project: str = ""
    iac_git_repo: str = ""
    iac_base_branch: str = "main"
    # Production ADO organization (required to use Promote to Production).
    ado_prod_org_url: str = ""
    ado_prod_pat: str = ""
    # Logging level for structured JSON output (e.g. DEBUG, INFO, WARNING, ERROR).
    log_level: str = "INFO"

    @classmethod
    def from_env_compat(cls):
        """Create settings accepting lowercase field names or common uppercase env vars.

        Accepts ADO_ORG_URL as well as ado_org_url so users can set either form.
        """
        data: dict = {}
        for field in (
            "ado_org_url", "ado_pat", "llm_api_key", "llm_base_url", "llm_model", "infra_dir",
            "iac_git_project", "iac_git_repo", "iac_base_branch",
            "ado_prod_org_url", "ado_prod_pat", "log_level",
        ):
            # prefer explicit env var matching field, then uppercase variant
            val = os.getenv(field) or os.getenv(field.upper())
            if val is not None:
                data[field] = val
        # Allow BaseSettings to also read from .env if present
        return cls(**data)


def _read_project_dev_model() -> str | None:
    try:
        import json as _json
        from pathlib import Path

        # Search upward from this file for a top-level `ralph/settings.json` so the
        # project setting can be discovered regardless of whether the app is
        # executed from the backend/ subdirectory or the repository root.
        p = Path(__file__).resolve().parent
        for _ in range(6):
            candidate = p / "ralph" / "settings.json"
            if candidate.exists():
                with open(candidate, encoding="utf-8") as f:
                    _proj_settings = _json.load(f)
                if isinstance(_proj_settings, dict):
                    return _proj_settings.get("devModel")
            if p.parent == p:
                break
            p = p.parent
    except Exception:
        return None


# Construct settings from environment, then prefer project devModel if present
settings = Settings.from_env_compat()
_dev_model = _read_project_dev_model()
if _dev_model:
    try:
        # Some BaseSettings implementations may prevent simple attribute assignment.
        # Recreate a Settings instance that respects env overrides but forces the
        # devModel value from the project settings so tests and local development
        # use the intended model.
        data = settings.model_dump() if hasattr(settings, "model_dump") else settings.__dict__
        data["llm_model"] = _dev_model
        settings = Settings(**data)
    except Exception:
        # Last-resort fallback: try attribute assignment
        try:
            object.__setattr__(settings, "llm_model", _dev_model)
        except Exception:
            pass

# Ensure the top-level ralph/settings.json devModel is applied even if the
# module import path differs from test runtime expectations.
try:
    import json as _json
    from pathlib import Path as _Path

    repo_root_candidate = _Path(__file__).resolve().parent.parent.parent
    proj_settings_file = repo_root_candidate / "ralph" / "settings.json"
    if proj_settings_file.exists():
        with open(proj_settings_file, encoding="utf-8") as f:
            _proj = _json.load(f)
        _dm = _proj.get("devModel") if isinstance(_proj, dict) else None
        if _dm:
            try:
                object.__setattr__(settings, "llm_model", _dm)
            except Exception:
                try:
                    if hasattr(settings, "model_dump"):
                        data = settings.model_dump()
                    else:
                        data = settings.__dict__
                    data["llm_model"] = _dm
                    settings = Settings(**data)
                except Exception:
                    pass
except Exception:
    pass

