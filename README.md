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

## Run in Azure ML

The `azure` configuration environment (`conf/azure`) runs the same pipeline as
one Azure ML command job. Input and output folders arrive as runtime
parameters (`raw_dir`, `model_dir`, `reference_dir`), and the MLflow tracking
URI comes from the job environment. The YAML files are in `azure/`. The
commands assume the default resource group and workspace are configured
(`az configure --defaults group=<rg> workspace=<workspace>`).

```bash
az ml data create -f azure/data-raw.yml --query version -o tsv
az ml environment create -f azure/environment.yml --query version -o tsv
JOB=$(az ml job create -f azure/job.yml --query name -o tsv)
az ml job show -n "$JOB" --query status -o tsv
az ml model create -f azure/model.yml \
  --set path="azureml://jobs/$JOB/outputs/models/paths/gbm" \
  --query "{name:name,version:version}"
```

Repeat the status check until it reports `Completed`; register the model only
then. The image requirements in `azure/environment/requirements.txt` are
exported from the lock file and checked in CI:

```bash
uv export --no-dev --group azure --no-hashes --no-emit-project > azure/environment/requirements.txt
```

The `azure` environment can be checked without Azure, since the three
parameters are plain folders:

```bash
# conf/azure leaves the tracking URI to the environment, so set one locally
export MLFLOW_TRACKING_URI=sqlite:///mlflow.db
uv run kedro run --env azure --params "raw_dir=data/01_raw,model_dir=/tmp/kedro-azure/models,reference_dir=/tmp/kedro-azure/reference"
```

Without `--params` the run stops and names the missing key.

## Deploy to an endpoint

The registered model is served as an MLflow no-code deployment (no scoring
script, no environment) on a managed online endpoint with Microsoft Entra
authentication. Choose a unique `<suffix>` for the endpoint name.

```bash
ENDPOINT=claims-frequency-<suffix>
az ml online-endpoint create -f azure/endpoint.yml --name "$ENDPOINT" --query provisioning_state -o tsv
az ml online-deployment create -f azure/deployment.yml --endpoint-name "$ENDPOINT" --all-traffic --query provisioning_state -o tsv
uv run python -m claims_frequency.serving --rows 5 --seed 1 --out request.json
az ml online-endpoint invoke -n "$ENDPOINT" --request-file request.json
uv run python -m claims_frequency.serving --rows 200 --seed 1 --shifted --out request-shifted.json
az monitor app-insights query --app <app-insights-name> --analytics-query "$(cat azure/queries/requests.kql)" --query "tables[0].rows"
az monitor app-insights query --app <app-insights-name> --analytics-query "$(sed "s/<operation-id>/$OPERATION_ID/" azure/queries/traces.kql)" --query "tables[0].rows"
az ml online-endpoint delete -n "$ENDPOINT" --yes --no-wait
```

`--shifted` simulates a drifting portfolio (younger drivers, higher
bonus-malus, denser regions). The endpoint bills while it exists; delete it
when you are done. Take `OPERATION_ID` from the `operation_Id` of a request row (for example from `requests | take 5`; the summary query does not return it).

## Licence

MIT. See [LICENSE](LICENSE).
