from pathlib import Path
from typing import Any

import pytest
from kedro.config import OmegaConfigLoader

ROOT = Path(__file__).parent.parent


def _load_config(env: str, key: str, params: dict[str, Any] | None = None) -> Any:
    loader = OmegaConfigLoader(
        conf_source=str(ROOT / "conf"),
        base_env="base",
        default_run_env=env,
        runtime_params=params or {},
        config_patterns={"mlflow": ["mlflow*"]},
    )
    return dict(loader[key])


def _load_catalog(env: str, params: dict[str, Any]) -> dict[str, Any]:
    config: dict[str, Any] = _load_config(env, "catalog", params)
    return config


def test_azure_catalog_resolves_with_runtime_params(tmp_path: Path) -> None:
    catalog = _load_catalog(
        "azure", {"raw_dir": "/in", "model_dir": "/out/m", "reference_dir": "/out/r"}
    )
    assert catalog["policies_raw"]["filepath"] == "/in/policies.parquet"
    assert catalog["claims_raw"]["filepath"] == "/in/claims.parquet"
    assert catalog["{ns}.model"]["filepath"] == "/out/m/{ns}"
    assert catalog["train"]["filepath"] == "/out/r/train.parquet"


def test_azure_catalog_without_runtime_params_names_the_missing_key() -> None:
    with pytest.raises(Exception, match="raw_dir"):
        _load_catalog("azure", {})


def test_azure_mlflow_config_leaves_tracking_uri_to_the_environment() -> None:
    assert _load_config("azure", "mlflow")["server"]["mlflow_tracking_uri"] is None
