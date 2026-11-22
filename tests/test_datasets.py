import pandas as pd

from claims_frequency.datasets import example_frame


def test_mapping_example_becomes_a_one_row_frame() -> None:
    args = {"input_example": {"Area": "C", "DrivAge": 45}, "other": 1}
    result = example_frame(args)
    pd.testing.assert_frame_equal(
        result["input_example"], pd.DataFrame({"Area": ["C"], "DrivAge": [45]})
    )
    assert result["other"] == 1
    assert isinstance(args["input_example"], dict)  # input untouched


def test_save_args_without_mapping_example_pass_through() -> None:
    args = {"other": 1}
    assert example_frame(args) is args
