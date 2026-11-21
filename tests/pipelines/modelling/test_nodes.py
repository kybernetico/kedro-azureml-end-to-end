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
    "gbm": {"max_iter": 200, "learning_rate": 0.1, "max_leaf_nodes": 31},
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
