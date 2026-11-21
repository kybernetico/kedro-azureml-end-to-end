"""Nodes of the data processing pipeline."""

import logging

import pandas as pd

logger = logging.getLogger(__name__)


def clean_policies(policies: pd.DataFrame, max_exposure: float) -> pd.DataFrame:
    """Type the policy IDs, clip the exposure and drop the claim count.

    Args:
        policies: Raw policies with the ``OpenML`` dtypes.
        max_exposure: Upper bound for ``Exposure``.

    Returns:
        One row per policy with an integer ``IDpol``. ``VehGas`` loses the
        quote characters that the raw data carries.

    Raises:
        ValueError: If ``IDpol`` is not unique.
    """
    if policies["IDpol"].duplicated().any():
        raise ValueError("IDpol must be unique in policies")
    return policies.assign(
        IDpol=policies["IDpol"].astype("int64"),
        Exposure=policies["Exposure"].clip(upper=max_exposure),
        VehGas=policies["VehGas"].str.strip("'"),
    ).drop(columns="ClaimNb")


def join_policies_claims(
    policies: pd.DataFrame,
    claims_per_policy: pd.DataFrame,
    max_claim_count: int,
) -> pd.DataFrame:
    """Attach the claims to every policy and clip the claim count.

    Args:
        policies: Cleaned policies from ``clean_policies``.
        claims_per_policy: One row per ``IDpol`` from ``aggregate_claims``.
        max_claim_count: Upper bound for ``claim_count``.

    Returns:
        One row per policy. Policies without claims get zeros. Claims without
        a policy are dropped and logged.
    """
    orphans = claims_per_policy.loc[~claims_per_policy["IDpol"].isin(policies["IDpol"])]
    if not orphans.empty:
        logger.warning(
            "Dropped %d claim IDs without a policy (%d claims)",
            len(orphans),
            int(orphans["claim_count"].sum()),
        )
    return policies.merge(
        claims_per_policy, on="IDpol", how="left", validate="many_to_one"
    ).assign(
        claim_count=lambda df: (
            df["claim_count"].fillna(0).astype("int64").clip(upper=max_claim_count)
        ),
        claim_amount=lambda df: df["claim_amount"].fillna(0.0),
    )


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
