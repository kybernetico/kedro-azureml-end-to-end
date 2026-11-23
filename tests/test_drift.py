import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from claims_frequency.drift import (
    _shares,
    drift_report,
    js_distance,
    main,
    read_collected,
)
from claims_frequency.pipelines.data_processing.nodes import clean_policies
from claims_frequency.pipelines.modelling.nodes import FEATURES
from claims_frequency.sample import make_sample
from claims_frequency.serving import shift_portfolio


def _rows(n: int = 200) -> pd.DataFrame:
    policies, _ = make_sample(n, seed=0)
    return clean_policies(policies, max_exposure=1.0)[list(FEATURES)]


def _event(time: str, rows: pd.DataFrame) -> str:
    return json.dumps(
        {
            "time": time,
            "type": "azureml.inference.model_inputs",
            "data": rows.to_dict("records"),
        }
    )


def test_distance_is_zero_for_identical_and_one_for_disjoint_categories() -> None:
    same = pd.Series(["A", "B", "B"])
    assert js_distance(same, same) == pytest.approx(0.0, abs=1e-9)
    assert js_distance(pd.Series(["A", "A"]), pd.Series(["B", "B"])) == pytest.approx(
        1.0
    )


def test_distance_is_bounded_and_grows_with_the_shift_for_numbers() -> None:
    low = pd.Series(range(0, 100))
    high = pd.Series(range(50, 150))
    assert 0.0 < js_distance(low, high) < 1.0
    assert js_distance(low, low) == pytest.approx(0.0, abs=1e-9)
    # Everything beyond the reference range lands in the last reference bin.
    assert js_distance(low, pd.Series(range(1000, 1100))) > js_distance(low, high)


def test_distance_has_the_exact_value_of_the_definition() -> None:
    # Base 2, square root of the divergence: 0.5579 as scipy's jensenshannon.
    value = js_distance(pd.Series(["A", "A"]), pd.Series(["A", "B"]))
    assert value == pytest.approx(0.5579, abs=1e-4)


def test_numeric_reference_is_binned_into_ten_equal_deciles() -> None:
    p, q = _shares(pd.Series(range(100)), pd.Series(range(100)))
    # Ten decile bins plus the bin for missing values.
    assert p == pytest.approx([0.1] * 10 + [0.0])
    assert q == pytest.approx(p)


def test_missing_numbers_count_as_their_own_bin() -> None:
    reference = pd.Series(range(100))
    assert js_distance(reference, pd.Series([np.nan] * 5)) == pytest.approx(1.0)
    assert js_distance(reference, pd.Series(["x"] * 5)) == pytest.approx(1.0)


def test_numbers_sent_as_text_are_read_as_numbers() -> None:
    reference = pd.Series(range(100))
    assert js_distance(reference, pd.Series(["5", "50", "95"])) == js_distance(
        reference, pd.Series([5, 50, 95])
    )


def test_a_reference_with_missing_numbers_is_rejected() -> None:
    with pytest.raises(ValueError, match="reference"):
        js_distance(pd.Series([1.0, np.nan, 3.0]), pd.Series([1.0, 2.0]))


def test_missing_categories_are_a_category_of_their_own() -> None:
    reference = pd.Series(["A", "B"])
    value = js_distance(reference, pd.Series(["A", None]))
    assert value == pytest.approx(js_distance(reference, pd.Series(["A", "<missing>"])))
    assert 0.0 < value < 1.0


def test_distance_handles_a_constant_numeric_reference() -> None:
    constant = pd.Series([5] * 20)
    assert js_distance(constant, constant) == pytest.approx(0.0, abs=1e-9)
    assert js_distance(constant, pd.Series([9] * 20)) == pytest.approx(1.0)


def test_distance_rejects_empty_input() -> None:
    with pytest.raises(ValueError, match="empty"):
        js_distance(pd.Series([1, 2]), pd.Series([], dtype="int64"))


def test_report_flags_the_shifted_features_only() -> None:
    rows = _rows()
    report = drift_report(rows, shift_portfolio(rows), threshold=0.1).set_index(
        "feature"
    )
    assert list(report.index) == list(FEATURES)
    assert report.loc[["DrivAge", "BonusMalus", "Density", "Area"], "drifted"].all()
    assert not report.loc[
        ["VehPower", "VehAge", "VehBrand", "VehGas", "Region"], "drifted"
    ].any()
    assert report.loc["VehGas", "distance"] == pytest.approx(0.0, abs=1e-9)


def test_report_names_a_missing_feature() -> None:
    rows = _rows()
    with pytest.raises(ValueError, match="VehGas"):
        drift_report(rows, rows.drop(columns="VehGas"), threshold=0.1)


def test_read_collected_flattens_events_and_filters_by_time(tmp_path: Path) -> None:
    rows = _rows(20)
    folder = tmp_path / "model_inputs" / "2026" / "11" / "22" / "11"
    folder.mkdir(parents=True)
    (folder / "a.jsonl").write_text(
        _event("2026-11-22T11:09:23Z", rows.head(3))
        + "\n"
        + _event("2026-11-22T11:12:00Z", rows.head(5))
        + "\n"
    )
    assert len(read_collected(tmp_path)) == 8
    assert len(read_collected(tmp_path, until="2026-11-22T11:10:00Z")) == 3
    assert len(read_collected(tmp_path, since="2026-11-22T11:10:00Z")) == 5
    assert list(read_collected(tmp_path).columns) == list(FEATURES)


def test_read_collected_includes_since_and_excludes_until(tmp_path: Path) -> None:
    rows = _rows(20)
    (tmp_path / "a.jsonl").write_text(
        _event("2026-11-22T11:10:00Z", rows.head(1))
        + "\n"
        + _event("2026-11-22T11:11:00Z", rows.head(2))
        + "\n"
    )
    window = {"since": "2026-11-22T11:10:00Z", "until": "2026-11-22T11:11:00Z"}
    assert len(read_collected(tmp_path, **window)) == 1


def test_read_collected_ignores_events_of_other_types(tmp_path: Path) -> None:
    rows = _rows(20)
    outputs = json.dumps(
        {
            "time": "2026-11-22T11:10:00Z",
            "type": "azureml.inference.model_outputs",
            "data": [{"0": 0.1}],
        }
    )
    (tmp_path / "a.jsonl").write_text(
        outputs + "\n" + _event("2026-11-22T11:10:00Z", rows.head(4)) + "\n"
    )
    assert len(read_collected(tmp_path)) == 4


def test_read_collected_rejects_a_folder_without_events(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="no collected rows"):
        read_collected(tmp_path)


def test_cli_prints_one_line_per_feature(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    rows = _rows()
    reference = tmp_path / "train.parquet"
    rows.to_parquet(reference)
    (tmp_path / "collected").mkdir()
    (tmp_path / "collected" / "a.jsonl").write_text(
        _event("2026-11-22T11:12:00Z", shift_portfolio(rows)) + "\n"
    )
    main(["--reference", str(reference), "--collected", str(tmp_path / "collected")])
    out = capsys.readouterr().out
    assert all(feature in out for feature in FEATURES)
    assert "200 collected rows" in out
