"""Modelling pipeline definition."""

from kedro.pipeline import Pipeline, node, pipeline

from claims_frequency.pipelines.modelling.nodes import (
    business_value,
    evaluate,
    split_data,
    to_tracked_metrics,
    train_model,
)


def _model_pipeline(namespace: str) -> Pipeline:
    return pipeline(
        [
            node(
                train_model,
                inputs=["train", "params:model_type", "params:hyperparameters"],
                outputs="model",
                name="train_model_node",
            ),
            node(
                evaluate,
                inputs=["model", "train", "test"],
                outputs="metrics",
                name="evaluate_node",
            ),
            node(
                business_value,
                inputs=["metrics", "params:business_value"],
                outputs="value",
                name="business_value_node",
            ),
            node(
                to_tracked_metrics,
                inputs=["metrics", "value"],
                outputs="tracked_metrics",
                name="track_metrics_node",
            ),
        ],
        inputs={"train", "test"},
        parameters={"params:business_value"},
        namespace=namespace,
    )


def create_pipeline() -> Pipeline:
    """Split once, then train, evaluate and value a GLM and a GBM."""
    split = pipeline(
        [
            node(
                split_data,
                inputs=[
                    "model_input",
                    "params:modelling.test_size",
                    "params:modelling.random_state",
                ],
                outputs=["train", "test"],
                name="split_data_node",
            )
        ]
    )
    return split + _model_pipeline("glm") + _model_pipeline("gbm")
