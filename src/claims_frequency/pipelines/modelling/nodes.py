"""Nodes of the modelling pipeline."""

from collections.abc import Mapping
from typing import Any, Final

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.linear_model import PoissonRegressor
from sklearn.metrics import mean_poisson_deviance
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

FEATURES: Final[tuple[str, ...]] = (
    "Area",
    "VehPower",
    "VehAge",
    "DrivAge",
    "BonusMalus",
    "VehBrand",
    "VehGas",
    "Density",
    "Region",
)
CATEGORICAL: Final[tuple[str, ...]] = ("Area", "VehBrand", "VehGas", "Region")
NUMERIC: Final[tuple[str, ...]] = tuple(f for f in FEATURES if f not in CATEGORICAL)
TOP_SHARE: Final[float] = 0.1


def split_data(
    model_input: pd.DataFrame, test_size: float, random_state: int
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Split the policies randomly into a train and a test frame."""
    train, test = train_test_split(
        model_input, test_size=test_size, random_state=random_state
    )
    return train, test


def train_model(
    train: pd.DataFrame, model_type: str, hyperparameters: Mapping[str, Any]
) -> Pipeline:
    """Fit a Poisson frequency model on ``claim_count / Exposure``.

    Args:
        train: Training policies with the ``FEATURES``, ``claim_count`` and
            ``Exposure``.
        model_type: ``"glm"`` or ``"gbm"``.
        hyperparameters: Keyword arguments of the estimator.

    Returns:
        A fitted pipeline that maps raw feature rows to expected claims per
        year of exposure. Unknown categories are encoded as all zeros.

    Raises:
        ValueError: If ``model_type`` is unknown.
    """
    estimator: PoissonRegressor | HistGradientBoostingRegressor
    if model_type == "glm":
        estimator = PoissonRegressor(**hyperparameters)
    elif model_type == "gbm":
        estimator = HistGradientBoostingRegressor(loss="poisson", **hyperparameters)
    else:
        raise ValueError(f"model_type must be 'glm' or 'gbm', got {model_type!r}")
    encoder = ColumnTransformer(
        [
            (
                "categorical",
                OneHotEncoder(handle_unknown="ignore", sparse_output=False),
                list(CATEGORICAL),
            ),
            ("numeric", StandardScaler(), list(NUMERIC)),
        ]
    )
    return Pipeline([("encode", encoder), ("model", estimator)]).fit(
        train[list(FEATURES)],
        train["claim_count"] / train["Exposure"],
        model__sample_weight=train["Exposure"],
    )


def _frequency(frame: pd.DataFrame) -> float:
    return float(frame["claim_count"].sum() / frame["Exposure"].sum())


def evaluate(
    model: Pipeline, train: pd.DataFrame, test: pd.DataFrame
) -> dict[str, float]:
    """Score the model on the test frame.

    Returns:
        ``poisson_deviance`` (exposure-weighted mean on test),
        ``poisson_deviance_baseline`` (same for the constant train frequency),
        ``deviance_reduction`` (1 - ratio) and ``lift_top_decile`` (observed
        frequency in the 10 % of test exposure with the highest prediction,
        divided by the overall test frequency).
    """
    observed = test["claim_count"] / test["Exposure"]
    predicted = model.predict(test[list(FEATURES)])
    deviance = mean_poisson_deviance(
        observed, predicted, sample_weight=test["Exposure"]
    )
    baseline = mean_poisson_deviance(
        observed,
        np.full(len(test), _frequency(train)),
        sample_weight=test["Exposure"],
    )
    ranked = test.iloc[np.argsort(-predicted, kind="stable")]
    # Share of each row inside the top 10 % of exposure; the crossing row counts
    # only for the part that fits, so the group has exactly 10 % of the exposure.
    exposure_before = ranked["Exposure"].cumsum() - ranked["Exposure"]
    room = TOP_SHARE * ranked["Exposure"].sum() - exposure_before
    share = (room / ranked["Exposure"]).clip(0.0, 1.0)
    top_frequency = (share * ranked["claim_count"]).sum() / (
        share * ranked["Exposure"]
    ).sum()
    return {
        "poisson_deviance": float(deviance),
        "poisson_deviance_baseline": float(baseline),
        "deviance_reduction": float(1 - deviance / baseline),
        "lift_top_decile": float(top_frequency) / _frequency(test),
    }


def business_value(
    metrics: Mapping[str, float], assumptions: Mapping[str, float]
) -> dict[str, float]:
    """Turn the deviance reduction into a yearly net value in euros."""
    benefit = (
        assumptions["portfolio_claims_cost_eur"]
        * assumptions["recoverable_share"]
        * max(0.0, metrics["deviance_reduction"])
    )
    cost = (
        assumptions["build_cost_eur"] / assumptions["amortisation_years"]
        + assumptions["run_cost_eur_per_year"]
    )
    net = benefit - cost
    return {
        "annual_benefit_eur": benefit,
        "annual_cost_eur": cost,
        "net_value_eur": net,
        "go": 1.0 if net > 0 else 0.0,
    }


def to_tracked_metrics(
    metrics: Mapping[str, float], value: Mapping[str, float]
) -> dict[str, dict[str, float]]:
    """Merge both dicts into the ``{key: {value, step}}`` form that kedro-mlflow logs."""
    return {k: {"value": v, "step": 0} for k, v in {**metrics, **value}.items()}
