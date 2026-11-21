import pandas as pd

from claims_frequency.sample import POLICY_COLUMNS, make_sample


def test_sample_has_raw_schema() -> None:
    policies, claims = make_sample(n_policies=50, seed=0)
    assert list(policies.columns) == POLICY_COLUMNS
    assert list(claims.columns) == ["IDpol", "ClaimAmount"]
    assert policies["IDpol"].is_unique
    assert len(policies) == 50


def test_sample_has_raw_dtypes() -> None:
    policies, claims = make_sample(n_policies=50, seed=0)
    assert policies.dtypes.astype(str).to_dict() == {
        "IDpol": "float64",
        "ClaimNb": "int64",
        "Exposure": "float64",
        "Area": "category",
        "VehPower": "int64",
        "VehAge": "int64",
        "DrivAge": "int64",
        "BonusMalus": "int64",
        "VehBrand": "category",
        "VehGas": "str",
        "Density": "int64",
        "Region": "category",
    }
    assert claims.dtypes.astype(str).to_dict() == {
        "IDpol": "int64",
        "ClaimAmount": "float64",
    }


def test_sample_is_deterministic() -> None:
    a, _ = make_sample(n_policies=50, seed=1)
    b, _ = make_sample(n_policies=50, seed=1)
    pd.testing.assert_frame_equal(a, b)


def test_sample_contains_policies_with_and_without_claims() -> None:
    policies, claims = make_sample(n_policies=500, seed=0)
    with_claims = set(claims["IDpol"])
    assert 0 < len(with_claims) < len(policies)
