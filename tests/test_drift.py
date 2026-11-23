import json
from pathlib import Path

import pandas as pd
import pytest

from claims_frequency.drift import drift_report, js_distance, main, read_collected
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


def test_distance_is_symmetric_and_bounded_for_numbers() -> None:
    low = pd.Series(range(0, 100))
    high = pd.Series(range(50, 150))
    assert 0.0 < js_distance(low, high) < 1.0
    assert js_distance(low, low) == pytest.approx(0.0, abs=1e-9)
    # Everything beyond the reference range lands in the last reference bin.
    assert js_distance(low, pd.Series(range(1000, 1100))) > js_distance(low, high)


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
