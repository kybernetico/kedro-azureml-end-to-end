"""Catalog dataset for the model folder that Azure ML serves."""

from typing import Any

import pandas as pd
from kedro_mlflow.io.models import MlflowModelLocalFileSystemDataset


def example_frame(save_args: dict[str, Any]) -> dict[str, Any]:
    """Return save_args with a mapping `input_example` turned into a one-row frame.

    YAML can only express the example as a mapping, which MLflow stores as type
    `json_object`. The Azure ML scoring script of an MLflow no-code deployment
    needs type `dataframe` and fails at start-up otherwise.
    """
    example = save_args.get("input_example")
    if not isinstance(example, dict):
        return save_args
    return {**save_args, "input_example": pd.DataFrame([example])}


class FrameExampleModelDataset(MlflowModelLocalFileSystemDataset):  # type: ignore[misc]
    """`MlflowModelLocalFileSystemDataset` whose input example is a DataFrame."""

    def __init__(
        self, *, save_args: dict[str, Any] | None = None, **kwargs: Any
    ) -> None:
        super().__init__(save_args=example_frame(save_args or {}), **kwargs)
