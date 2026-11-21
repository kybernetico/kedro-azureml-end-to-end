import logging

import numpy as np
import pandas as pd
import pytest

from claims_frequency.pipelines.data_processing.nodes import (
    aggregate_claims,
    clean_policies,
    join_policies_claims,
)
from claims_frequency.sample import make_sample


def policies(ids: list[int], exposure: float = 0.5) -> pd.DataFrame:
    """Valid raw policy rows (real dtypes and quoted ``VehGas``) with these IDs."""
    frame, _ = make_sample(n_policies=len(ids), seed=0)
    return frame.assign(IDpol=np.array(ids, dtype="float64"), Exposure=exposure)


def claims_pp(spec: dict[int, tuple[int, float]]) -> pd.DataFrame:
    """Per-policy claims in the shape ``aggregate_claims`` returns."""
    return pd.DataFrame(
        [(pol, count, amount) for pol, (count, amount) in spec.items()],
        columns=["IDpol", "claim_count", "claim_amount"],
    ).astype({"IDpol": "int64", "claim_count": "int64", "claim_amount": "float64"})


def test_aggregate_claims_counts_and_sums() -> None:
    claims = pd.DataFrame({"IDpol": [1, 1, 2], "ClaimAmount": [100.0, 50.0, 10.0]})
    out = aggregate_claims(claims).set_index("IDpol")
    assert out.loc[1, "claim_count"] == 2
    assert out.loc[1, "claim_amount"] == 150.0
    assert out.loc[2, "claim_count"] == 1


def test_aggregate_claims_empty_input_keeps_columns() -> None:
    out = aggregate_claims(
        pd.DataFrame(
            {
                "IDpol": pd.Series(dtype="int64"),
                "ClaimAmount": pd.Series(dtype="float64"),
            }
        )
    )
    assert list(out.columns) == ["IDpol", "claim_count", "claim_amount"]
    assert out.dtypes.astype(str).to_dict() == {
        "IDpol": "int64",
        "claim_count": "int64",
        "claim_amount": "float64",
    }
    assert out.empty


def test_policy_without_claims_gets_zero() -> None:
    out = join_policies_claims(
        clean_policies(policies([1, 2]), max_exposure=1.0),
        claims_pp({1: (2, 300.0)}),
        max_claim_count=4,
    ).set_index("IDpol")
    assert out.loc[2, "claim_count"] == 0 and out.loc[2, "claim_amount"] == 0.0
    assert not out.isna().any().any()
    assert list(out.reset_index().columns) == [
        "IDpol",
        "Exposure",
        "Area",
        "VehPower",
        "VehAge",
        "DrivAge",
        "BonusMalus",
        "VehBrand",
        "VehGas",
        "Density",
        "Region",
        "claim_count",
        "claim_amount",
    ]


def test_claims_without_policy_are_dropped_and_logged(
    caplog: pytest.LogCaptureFixture,
) -> None:
    with caplog.at_level(logging.WARNING):
        out = join_policies_claims(
            policies([1]), claims_pp({1: (1, 10.0), 99: (1, 5.0)}), max_claim_count=4
        )
    assert (
        list(out["IDpol"]) == [1]
        and "1" in caplog.text
        and "without a policy" in caplog.text
    )


def test_claim_count_is_clipped_not_dropped() -> None:
    out = join_policies_claims(
        policies([1]), claims_pp({1: (9, 10.0)}), max_claim_count=4
    )
    assert len(out) == 1 and out.loc[0, "claim_count"] == 4


def test_exposure_is_clipped_not_dropped() -> None:
    out = clean_policies(policies([1], exposure=1.7), max_exposure=1.0)
    assert len(out) == 1 and out.loc[0, "Exposure"] == 1.0


def test_duplicate_policy_id_fails() -> None:
    with pytest.raises(ValueError, match="IDpol"):
        clean_policies(policies([1, 1]), max_exposure=1.0)


def test_clean_policies_drops_claimnb() -> None:
    assert "ClaimNb" not in clean_policies(policies([1]), max_exposure=1.0).columns


def test_clean_policies_strips_quotes_from_vehgas() -> None:
    out = clean_policies(policies([1]).assign(VehGas="'Regular'"), max_exposure=1.0)
    assert out["VehGas"].tolist() == ["Regular"]


def test_nodes_do_not_mutate_their_input() -> None:
    raw = policies([1], exposure=1.7)
    before = raw.copy()
    clean_policies(raw, max_exposure=1.0)
    pd.testing.assert_frame_equal(raw, before)
