"""Download the OpenML datasets. The only module that performs network I/O."""

from pathlib import Path

from sklearn.datasets import fetch_openml

POLICIES_ID = 41214  # freMTPL2freq
CLAIMS_ID = 41215  # freMTPL2sev
RAW_DIR = Path("data/01_raw")


def main() -> None:
    """Fetch both datasets and write them to ``data/01_raw/``."""
    policies = fetch_openml(data_id=POLICIES_ID, as_frame=True).frame
    claims = fetch_openml(data_id=CLAIMS_ID, as_frame=True).frame
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    policies.to_parquet(RAW_DIR / "policies.parquet", index=False)
    claims.to_parquet(RAW_DIR / "claims.parquet", index=False)


if __name__ == "__main__":
    main()
