"""Data processing pipeline definition."""

from kedro.pipeline import Pipeline, node, pipeline

from claims_frequency.pipelines.data_processing.nodes import (
    aggregate_claims,
    clean_policies,
    join_policies_claims,
)


def create_pipeline() -> Pipeline:
    """Create the data processing pipeline."""
    return pipeline(
        [
            node(
                clean_policies,
                inputs=["policies_raw", "params:data_processing.max_exposure"],
                outputs="policies_clean",
                name="clean_policies_node",
            ),
            node(
                aggregate_claims,
                inputs="claims_raw",
                outputs="claims_per_policy",
                name="aggregate_claims_node",
            ),
            node(
                join_policies_claims,
                inputs=[
                    "policies_clean",
                    "claims_per_policy",
                    "params:data_processing.max_claim_count",
                ],
                outputs="model_input",
                name="join_policies_claims_node",
            ),
        ]
    )
