import pandas as pd

from claims_frequency.pipelines.data_processing.nodes import aggregate_claims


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
    assert out.empty
