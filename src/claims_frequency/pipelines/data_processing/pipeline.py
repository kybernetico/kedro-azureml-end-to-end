"""Data processing pipeline definition."""

from kedro.pipeline import Pipeline, node, pipeline

from claims_frequency.pipelines.data_processing.nodes import aggregate_claims


def create_pipeline() -> Pipeline:
    """Create the data processing pipeline."""
    return pipeline(
        [
            node(
                aggregate_claims,
                inputs="claims_raw",
                outputs="claims_per_policy",
                name="aggregate_claims_node",
            ),
        ]
    )
