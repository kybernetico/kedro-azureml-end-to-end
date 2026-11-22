import json
from pathlib import Path
from typing import Any, cast

import pandas as pd
import pytest

from claims_frequency.pipelines.data_processing.nodes import clean_policies
from claims_frequency.pipelines.modelling.nodes import FEATURES
from claims_frequency.sample import make_sample
from claims_frequency.serving import main, request_payload, shift_portfolio

NUMERIC = ("VehPower", "VehAge", "DrivAge", "BonusMalus", "Density")
CATEGORICAL = ("Area", "VehBrand", "VehGas", "Region")


def _rows(n: int) -> pd.DataFrame:
    policies, _ = make_sample(200, seed=0)
    return clean_policies(policies, max_exposure=1.0)[list(FEATURES)].head(n)


def _input_data(payload: dict[str, object]) -> dict[str, list[Any]]:
    return cast(dict[str, list[Any]], payload["input_data"])


def test_payload_has_feature_columns_in_order() -> None:
    data = _input_data(request_payload(_rows(3)))
    assert data["columns"] == list(FEATURES)
    assert len(data["data"]) == 3


def test_payload_types_match_the_model_signature() -> None:
    row = _input_data(request_payload(_rows(1)))["data"][0]
    by_name = dict(zip(FEATURES, row, strict=True))
    assert all(type(by_name[c]) is int for c in NUMERIC)
    assert all(type(by_name[c]) is str for c in CATEGORICAL)


def test_payload_is_json_serialisable_from_categorical_and_numpy_input() -> None:
    json.dumps(request_payload(_rows(2).astype({"Area": "category"})))


def test_payload_rejects_missing_feature() -> None:
    with pytest.raises(ValueError, match="VehGas"):
        request_payload(_rows(1).drop(columns="VehGas"))


def test_shift_moves_the_portfolio_and_keeps_bounds() -> None:
    rows = _rows(50)
    shifted = shift_portfolio(rows)
    assert len(shifted) == 50
    assert shifted["DrivAge"].min() >= 18 and shifted["BonusMalus"].max() <= 230
    assert (shifted["Area"] == "F").all()
    assert shifted["DrivAge"].mean() < rows["DrivAge"].mean()
    pd.testing.assert_frame_equal(rows, _rows(50))  # input untouched


def test_cli_writes_a_request_file_with_the_requested_rows(tmp_path: Path) -> None:
    source = tmp_path / "model_input.parquet"
    _rows(100).to_parquet(source)
    out = tmp_path / "request.json"
    main(
        [
            "--rows",
            "7",
            "--seed",
            "1",
            "--shifted",
            "--input",
            str(source),
            "--out",
            str(out),
        ]
    )
    data = _input_data(json.loads(out.read_text()))
    assert len(data["data"]) == 7
    assert data["columns"] == list(FEATURES)


def test_shift_applies_the_exact_arithmetic() -> None:
    rows = _rows(3).assign(
        DrivAge=[20, 50, 40], BonusMalus=[50, 220, 100], Density=[100, 200, 300]
    )
    shifted = shift_portfolio(rows)
    assert shifted["DrivAge"].tolist()[:2] == [18, 35]
    assert shifted["BonusMalus"].tolist()[:2] == [75, 230]
    assert shifted["Density"].tolist() == [300, 600, 900]
    assert pd.api.types.is_integer_dtype(shifted["Density"])
    assert (shifted["Area"] == "F").all()
