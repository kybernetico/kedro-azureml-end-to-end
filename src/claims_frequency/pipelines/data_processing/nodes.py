"""Nodes of the data processing pipeline."""

import pandas as pd


def aggregate_claims(claims: pd.DataFrame) -> pd.DataFrame:
    """Count and sum the claims per policy.

    Args:
        claims: One row per claim with ``IDpol`` and ``ClaimAmount``.

    Returns:
        One row per ``IDpol`` with ``claim_count`` and ``claim_amount``.
    """
    return claims.groupby("IDpol", as_index=False).agg(
        claim_count=("ClaimAmount", "size"),
        claim_amount=("ClaimAmount", "sum"),
    )
