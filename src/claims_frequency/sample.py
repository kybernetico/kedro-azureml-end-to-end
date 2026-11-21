"""Synthetic stand-in for the raw OpenML tables, used in CI."""

from pathlib import Path

import numpy as np
import pandas as pd

POLICY_COLUMNS: list[str] = [
    "IDpol",
    "ClaimNb",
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
]
AREAS = ["A", "B", "C", "D", "E", "F"]
BRANDS = ["B1", "B2", "B3", "B4", "B5", "B6", "B10", "B11", "B12", "B13", "B14"]
GAS = ["'Diesel'", "'Regular'"]
REGIONS = ["R11", "R21", "R22", "R24", "R31", "R41", "R52", "R82", "R91", "R93"]
CLAIM_PROBABILITY = 0.05
TWO_CLAIMS_PROBABILITY = 0.2
SAMPLE_DIR = Path("data/sample")


def make_sample(n_policies: int, seed: int) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Draw policies and claims with the dtypes of the raw OpenML tables.

    Returns:
        The policies frame (``POLICY_COLUMNS``) and the claims frame
        (``IDpol``, ``ClaimAmount``), one row per claim.
    """
    rng = np.random.default_rng(seed)
    id_pol = rng.choice(np.arange(1, 10 * n_policies + 1), n_policies, replace=False)
    has_claim = rng.random(n_policies) < CLAIM_PROBABILITY
    two_claims = has_claim & (rng.random(n_policies) < TWO_CLAIMS_PROBABILITY)
    claim_nb = has_claim.astype("int64") + two_claims.astype("int64")

    policies = pd.DataFrame(
        {
            "IDpol": id_pol.astype("float64"),
            "ClaimNb": claim_nb,
            "Exposure": rng.uniform(0.05, 1.0, n_policies).round(2),
            "Area": pd.Categorical(rng.choice(AREAS, n_policies), categories=AREAS),
            "VehPower": rng.integers(4, 16, n_policies).astype("int64"),
            "VehAge": rng.integers(0, 20, n_policies).astype("int64"),
            "DrivAge": rng.integers(18, 80, n_policies).astype("int64"),
            "BonusMalus": rng.integers(50, 150, n_policies).astype("int64"),
            "VehBrand": pd.Categorical(
                rng.choice(BRANDS, n_policies), categories=BRANDS
            ),
            "VehGas": pd.Series(rng.choice(GAS, n_policies), dtype="str"),
            "Density": rng.integers(1, 30_000, n_policies).astype("int64"),
            "Region": pd.Categorical(
                rng.choice(REGIONS, n_policies), categories=REGIONS
            ),
        },
        columns=POLICY_COLUMNS,
    )
    claims = pd.DataFrame(
        {
            "IDpol": np.repeat(id_pol, claim_nb).astype("int64"),
            "ClaimAmount": rng.lognormal(7.5, 1.0, int(claim_nb.sum())).round(2),
        }
    )
    return policies, claims


def main() -> None:
    """Write the sample tables to ``data/sample/``."""
    policies, claims = make_sample(n_policies=2000, seed=0)
    SAMPLE_DIR.mkdir(parents=True, exist_ok=True)
    policies.to_parquet(SAMPLE_DIR / "policies.parquet", index=False)
    claims.to_parquet(SAMPLE_DIR / "claims.parquet", index=False)


if __name__ == "__main__":
    main()
