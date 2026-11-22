import shutil
import warnings
from pathlib import Path

import mlflow
import numpy as np
import pandas as pd
import pytest
from kedro.framework.session import KedroSession
from kedro.framework.startup import bootstrap_project

from claims_frequency.pipelines.modelling.nodes import FEATURES
from claims_frequency.sample import make_sample

ROOT = Path(__file__).parent.parent


def test_default_pipeline_logs_metrics_and_signed_models(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    shutil.copy(ROOT / "pyproject.toml", tmp_path)
    shutil.copytree(
        ROOT / "conf", tmp_path / "conf", ignore=shutil.ignore_patterns("local")
    )
    (tmp_path / "src").mkdir()
    db = tmp_path / "mlflow.db"
    # env="ci" replaces conf/local, so the override goes into the ci copy.
    (tmp_path / "conf" / "ci" / "mlflow.yml").write_text(
        f"server:\n  mlflow_tracking_uri: sqlite:///{db}\n"
    )
    policies, claims = make_sample(n_policies=800, seed=0)
    (tmp_path / "data" / "sample").mkdir(parents=True)
    policies.to_parquet(tmp_path / "data" / "sample" / "policies.parquet")
    claims.to_parquet(tmp_path / "data" / "sample" / "claims.parquet")
    monkeypatch.chdir(tmp_path)

    bootstrap_project(tmp_path)
    # mlflow 3.18.0 wraps log_model in a "show user warnings once" filter that
    # overrides any ignore filter, so its type-hint and integer-column hints
    # can only be caught here, not filtered in pyproject.toml.
    with (
        warnings.catch_warnings(record=True) as caught,
        KedroSession.create(project_path=tmp_path, env="ci") as session,
    ):
        session.run()
    assert all(
        "Add type hints" in str(w.message) or "integer column" in str(w.message)
        for w in caught
    )

    # Raw rows as a JSON request carries them: categories arrive as plain strings.
    rows = (
        pd.read_parquet(tmp_path / "data" / "03_primary" / "model_input.parquet")[
            list(FEATURES)
        ]
        .head(5)
        .astype({"Area": object, "VehBrand": object, "Region": object})
    )
    client = mlflow.MlflowClient(tracking_uri=f"sqlite:///{db}")
    experiment = client.get_experiment_by_name("claims-frequency")
    assert experiment is not None
    runs = client.search_runs([experiment.experiment_id])
    assert len(runs) == 1
    metrics = runs[0].data.metrics
    assert "glm.deviance_reduction" in metrics
    assert "gbm.deviance_reduction" in metrics
    assert "gbm.net_value_eur" in metrics
    for name in ("glm", "gbm"):
        (model,) = client.search_logged_models(
            [experiment.experiment_id], filter_string=f"name = '{name}'"
        )
        info = mlflow.models.get_model_info(model.model_uri)
        assert info.signature is not None
        assert info.signature.inputs.input_names() == list(FEATURES)
        served = mlflow.pyfunc.load_model(model.model_uri)
        assert len(served.predict(rows)) == len(rows)
        unseen = served.predict(rows.assign(Region="Atlantis"))
        assert len(unseen) == len(rows) and np.isfinite(unseen).all()
