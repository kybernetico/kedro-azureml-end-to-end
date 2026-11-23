"""Compare the inputs an endpoint collected with the training data."""

import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path

import numpy as np
import pandas as pd

from claims_frequency.pipelines.modelling.nodes import FEATURES

DEFAULT_REFERENCE = Path("azure/reference/train.parquet")


def _shares(reference: pd.Series, current: pd.Series) -> tuple[np.ndarray, np.ndarray]:
    """Return the two distributions over the same bins or categories.

    Numeric features get ten bins from the deciles of the reference plus one
    bin for missing or non-numeric values, so that they show up as drift.

    Raises:
        ValueError: If a numeric reference has missing values.
    """
    if pd.api.types.is_numeric_dtype(reference):
        if reference.isna().any():
            raise ValueError("the reference has missing values in a feature")
        # Deciles of the reference: robust for skewed features such as Density.
        edges = np.unique(np.quantile(reference, np.linspace(0.1, 0.9, 9)))
        size = len(edges) + 2

        def bins(s: pd.Series) -> np.ndarray:
            numbers = pd.to_numeric(s, errors="coerce")
            index = np.searchsorted(edges, numbers.fillna(0.0).to_numpy())
            return np.bincount(
                np.where(numbers.isna(), size - 1, index), minlength=size
            ).astype(float)

        counts = [bins(reference), bins(current)]
    else:

        def labels_of(s: pd.Series) -> pd.Series:
            return s.astype("object").where(s.notna(), "<missing>").astype(str)

        labels = sorted({*labels_of(reference), *labels_of(current)})
        counts = [
            labels_of(s)
            .value_counts()
            .reindex(labels, fill_value=0)
            .to_numpy(dtype=float)
            for s in (reference, current)
        ]
    return counts[0] / counts[0].sum(), counts[1] / counts[1].sum()


def js_distance(reference: pd.Series, current: pd.Series) -> float:
    """Return the Jensen-Shannon distance (base 2): 0 is equal, 1 is disjoint.

    Raises:
        ValueError: If one of the series is empty.
    """
    if reference.empty or current.empty:
        raise ValueError("cannot compare an empty series")
    p, q = _shares(reference, current)
    m = (p + q) / 2

    def divergence(a: np.ndarray) -> float:
        mask = a > 0
        return float(np.sum(a[mask] * np.log2(a[mask] / m[mask])))

    return float(np.sqrt(max((divergence(p) + divergence(q)) / 2, 0.0)))


def drift_report(
    reference: pd.DataFrame, current: pd.DataFrame, threshold: float
) -> pd.DataFrame:
    """Return one row per feature: ``feature``, ``distance``, ``drifted``.

    Raises:
        ValueError: If a feature column is missing in either frame.
    """
    missing = [
        c for c in FEATURES if c not in reference.columns or c not in current.columns
    ]
    if missing:
        raise ValueError(f"missing feature columns: {', '.join(missing)}")
    distances = [js_distance(reference[c], current[c]) for c in FEATURES]
    return pd.DataFrame(
        {
            "feature": list(FEATURES),
            "distance": distances,
            "drifted": [d > threshold for d in distances],
        }
    )


def read_collected(
    folder: Path, since: str | None = None, until: str | None = None
) -> pd.DataFrame:
    """Return the rows of all ``*.jsonl`` files the data collector wrote.

    ``since`` (inclusive) and ``until`` (exclusive) are UTC timestamps in
    the collector's format, for example ``2026-11-22T11:10:00Z``. Only
    ``azureml.inference.model_inputs`` events are read, so the folder above
    ``model_inputs`` works too.

    Raises:
        ValueError: If no row is left.
    """
    events = [
        json.loads(line)
        for path in sorted(folder.rglob("*.jsonl"))
        for line in path.read_text().splitlines()
        if line.strip()
    ]
    rows = [
        row
        for event in events
        if event.get("type") == "azureml.inference.model_inputs"
        and (since is None or event["time"] >= since)
        and (until is None or event["time"] < until)
        for row in event["data"]
    ]
    if not rows:
        raise ValueError(f"no collected rows in {folder}")
    return pd.DataFrame(rows)[list(FEATURES)]


def main(argv: Sequence[str] | None = None) -> None:
    """Print the drift of each feature against the reference data."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reference", type=Path, default=DEFAULT_REFERENCE)
    parser.add_argument("--collected", type=Path, required=True)
    parser.add_argument("--since")
    parser.add_argument("--until")
    parser.add_argument("--threshold", type=float, default=0.1)
    args = parser.parse_args(argv)
    current = read_collected(args.collected, args.since, args.until)
    report = drift_report(pd.read_parquet(args.reference), current, args.threshold)
    table = report.to_string(index=False, float_format=lambda v: f"{v:.3f}")
    sys.stdout.write(
        f"{len(current)} collected rows, threshold {args.threshold}\n{table}\n"
    )


if __name__ == "__main__":
    main()
