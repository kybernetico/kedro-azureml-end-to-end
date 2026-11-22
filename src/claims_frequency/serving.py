"""Build scoring requests for the managed online endpoint."""

import argparse
import json
from collections.abc import Sequence
from pathlib import Path

import pandas as pd

from claims_frequency.pipelines.modelling.nodes import FEATURES

NUMERIC: tuple[str, ...] = ("VehPower", "VehAge", "DrivAge", "BonusMalus", "Density")
DEFAULT_INPUT = Path("data/03_primary/model_input.parquet")


def request_payload(rows: pd.DataFrame) -> dict[str, object]:
    """Return the Azure ML MLflow request body for ``rows``.

    Numeric features become Python ``int`` and the others ``str``, which is
    what the model signature accepts.

    Raises:
        ValueError: If a feature column is missing.
    """
    missing = [c for c in FEATURES if c not in rows.columns]
    if missing:
        raise ValueError(f"missing feature columns: {', '.join(missing)}")
    data = [
        [int(v) if c in NUMERIC else str(v) for c, v in zip(FEATURES, row, strict=True)]
        for row in rows[list(FEATURES)].itertuples(index=False, name=None)
    ]
    return {
        "input_data": {
            "columns": list(FEATURES),
            "index": list(range(len(data))),
            "data": data,
        }
    }


def shift_portfolio(rows: pd.DataFrame) -> pd.DataFrame:
    """Return a younger, riskier, denser portfolio to simulate drift."""
    return rows.assign(
        DrivAge=(rows["DrivAge"] - 15).clip(lower=18),
        BonusMalus=(rows["BonusMalus"] + 25).clip(upper=230),
        Density=(rows["Density"] * 3).astype("int64"),
        Area="F",
    )


def main(argv: Sequence[str] | None = None) -> None:
    """Sample rows from the model input and write a request file."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rows", type=int, default=200)
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--shifted", action="store_true")
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    rows = pd.read_parquet(args.input).sample(n=args.rows, random_state=args.seed)
    if args.shifted:
        rows = shift_portfolio(rows)
    args.out.write_text(json.dumps(request_payload(rows)))


if __name__ == "__main__":
    main()
