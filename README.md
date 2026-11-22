# claims-frequency

An end-to-end MLOps tutorial project built with Kedro. It predicts motor insurance
claim frequency, from raw data to a monitored model on Azure ML.

## Tutorial

This project is the example of a five-part tutorial series:

1. Part 1: link follows at publication
2. Part 2: link follows at publication
3. Part 3: link follows at publication
4. Part 4: link follows at publication
5. Part 5: link follows at publication

## Quick start

Requires [uv](https://docs.astral.sh/uv/). The project pins Python 3.12.

```bash
uv sync
uv run ruff check .
uv run ruff format --check .
uv run mypy
uv run pytest
```

## Data

The data comes from OpenML: `freMTPL2freq` (dataset id 41214) for the policies
and `freMTPL2sev` (dataset id 41215) for the claims. The datasets are released
under CC0.

Citation: C. Dutang and A. Charpentier (2018), CASdatasets.

## Get the data

```bash
uv run python -m claims_frequency.raw_data
```

This writes `data/01_raw/policies.parquet` and `data/01_raw/claims.parquet`.

## Run the pipeline

```bash
uv run python -m claims_frequency.sample
KEDRO_DISABLE_TELEMETRY=1 uv run kedro run --env ci
KEDRO_DISABLE_TELEMETRY=1 uv run kedro run
uv run kedro viz run
```

The first command writes a synthetic sample to `data/sample/`, and `--env ci`
runs the pipeline on it. CI runs the same sample. The last command runs the
pipeline on the real data from `data/01_raw/`.

## Train and track

```bash
KEDRO_DISABLE_TELEMETRY=1 uv run kedro run
uv run mlflow ui --backend-store-uri sqlite:///mlflow.db --port 5055
```

`kedro run` prints no metrics. Open the MLflow UI at <http://127.0.0.1:5055> to
see them.

The `modelling` pipeline splits the policies once and then trains, evaluates and
values a Poisson GLM (namespace `glm`) and a Poisson gradient boosting model
(namespace `gbm`). Metrics, business-value numbers and both models are logged to
the MLflow experiment `claims-frequency` in the local file `mlflow.db`.

## Licence

MIT. See [LICENSE](LICENSE).
