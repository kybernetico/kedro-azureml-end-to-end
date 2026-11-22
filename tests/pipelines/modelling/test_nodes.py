import math

import numpy as np
import pandas as pd
import pytest

from claims_frequency.pipelines.data_processing.nodes import (
    aggregate_claims,
    clean_policies,
    join_policies_claims,
)
from claims_frequency.pipelines.modelling.nodes import (
    FEATURES,
    business_value,
    evaluate,
    split_data,
    train_model,
)
from claims_frequency.sample import make_sample

HYPER: dict[str, dict[str, float]] = {
    "glm": {"alpha": 1.0e-4, "max_iter": 300},
    "gbm": {
        "max_iter": 200,
        "learning_rate": 0.1,
        "max_leaf_nodes": 31,
        "random_state": 42,
    },
}
A = {
    "portfolio_claims_cost_eur": 50_000_000.0,
    "recoverable_share": 0.02,
    "build_cost_eur": 150_000.0,
    "amortisation_years": 3.0,
    "run_cost_eur_per_year": 30_000.0,
}


@pytest.fixture(scope="module")
def model_input() -> pd.DataFrame:
    policies, claims = make_sample(n_policies=800, seed=0)
    return join_policies_claims(
        clean_policies(policies, max_exposure=1.0),
        aggregate_claims(claims),
        max_claim_count=4,
    )


@pytest.fixture(scope="module")
def split(model_input: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    return split_data(model_input, test_size=0.2, random_state=42)


@pytest.fixture(scope="module")
def train(split: tuple[pd.DataFrame, pd.DataFrame]) -> pd.DataFrame:
    return split[0]


@pytest.fixture(scope="module")
def test(split: tuple[pd.DataFrame, pd.DataFrame]) -> pd.DataFrame:
    return split[1]


def test_split_is_disjoint_and_complete(model_input: pd.DataFrame) -> None:
    train, test = split_data(model_input, test_size=0.2, random_state=42)
    assert set(train["IDpol"]).isdisjoint(test["IDpol"])
    assert len(train) + len(test) == len(model_input)


@pytest.mark.parametrize("model_type", ["glm", "gbm"])
def test_model_predicts_non_negative_frequency(
    model_type: str, train: pd.DataFrame
) -> None:
    model = train_model(train, model_type, HYPER[model_type])
    assert (model.predict(train[list(FEATURES)]) >= 0).all()


@pytest.mark.parametrize("model_type", ["glm", "gbm"])
def test_unseen_category_does_not_break_prediction(
    model_type: str, train: pd.DataFrame
) -> None:
    model = train_model(train, model_type, HYPER[model_type])
    row = train[list(FEATURES)].head(1).assign(Region="Atlantis")
    assert model.predict(row).shape == (1,)


def test_claim_amount_is_not_a_feature() -> None:
    assert "claim_amount" not in FEATURES and "IDpol" not in FEATURES


def test_unknown_model_type_fails(train: pd.DataFrame) -> None:
    with pytest.raises(ValueError, match="model_type"):
        train_model(train, "xgb", {})


def test_evaluate_reports_all_keys(train: pd.DataFrame, test: pd.DataFrame) -> None:
    m = evaluate(train_model(train, "glm", HYPER["glm"]), train, test)
    assert set(m) == {
        "poisson_deviance",
        "poisson_deviance_baseline",
        "deviance_reduction",
        "lift_top_decile",
    }
    assert m["poisson_deviance"] > 0 and m["lift_top_decile"] > 0


def test_business_value_formula() -> None:
    a = {
        "portfolio_claims_cost_eur": 1_000_000.0,
        "recoverable_share": 0.1,
        "build_cost_eur": 30_000.0,
        "amortisation_years": 3.0,
        "run_cost_eur_per_year": 5_000.0,
    }
    v = business_value({"deviance_reduction": 0.05}, a)
    assert v == {
        "annual_benefit_eur": 5_000.0,
        "annual_cost_eur": 15_000.0,
        "net_value_eur": -10_000.0,
        "go": 0.0,
    }


def test_business_value_ignores_negative_reduction() -> None:
    assert business_value({"deviance_reduction": -0.2}, A)["annual_benefit_eur"] == 0.0


class _FixedModel:
    """Stub with the ``predict`` of a fitted pipeline."""

    def __init__(self, values: list[float]) -> None:
        self._values = np.array(values)

    def predict(self, frame: pd.DataFrame) -> np.ndarray:
        assert len(frame) == len(self._values)
        return self._values


def _rows(exposure: list[float], claims: list[int]) -> pd.DataFrame:
    return pd.DataFrame(
        {
            **{f: [1] * len(exposure) for f in FEATURES},
            "Exposure": exposure,
            "claim_count": claims,
        }
    )


def _deviance(y: float, mu: float) -> float:
    return 2 * ((y * math.log(y / mu) if y > 0 else 0.0) - (y - mu))


def test_evaluate_matches_hand_computation() -> None:
    # Test rows (exposure, claims, prediction): (0.5, 0, 0.30) (0.1, 1, 0.90)
    # (1.0, 1, 0.20) (0.4, 0, 0.10). Test frequency 2 / 2.0 = 1.0, observed
    # y = claims / exposure = 0, 10, 1, 0. Train frequency 1 / 2 = 0.5, which
    # differs from the test frequency.
    # Deviance d(y, mu) = 2 * (y ln(y/mu) - (y - mu)), exposure-weighted mean:
    #   model:    (0.5*0.6 + 0.1*29.95892 + 1.0*1.618876 + 0.4*0.2) / 2 = 2.497384
    #   baseline: mu = 0.5 (TRAIN): (0.5*1 + 0.1*40.914646 + 1.0*0.386294 + 0.4*1) / 2
    #             = 2.688879
    #   reduction = 1 - 2.497384 / 2.688879 = 0.071217
    # Top 10 % of exposure = 0.2: all of row 2 (0.1) plus 0.1 of row 1 (weight 0.2,
    # no claims): frequency (1 + 0) / 0.2 = 5, lift 5 / 1.0 = 5. Top 10 % of rows
    # would be row 2 alone: 1 / 0.1 = 10.
    test = _rows([0.5, 0.1, 1.0, 0.4], [0, 1, 1, 0])
    train = _rows([1.0, 1.0], [0, 1])
    got = evaluate(_FixedModel([0.30, 0.90, 0.20, 0.10]), train, test)
    assert got["poisson_deviance"] == pytest.approx(2.497384, abs=1e-5)
    assert got["poisson_deviance_baseline"] == pytest.approx(2.688879, abs=1e-5)
    assert got["deviance_reduction"] == pytest.approx(0.071215, abs=1e-5)
    assert got["lift_top_decile"] == pytest.approx(5.0)
    # The hand numbers above agree with the formula.
    ys, mus, w = [0, 10, 1, 0], [0.3, 0.9, 0.2, 0.1], [0.5, 0.1, 1.0, 0.4]
    weighted = sum(wi * _deviance(y, m) for wi, y, m in zip(w, ys, mus, strict=True))
    assert got["poisson_deviance"] == pytest.approx(weighted / 2.0)
