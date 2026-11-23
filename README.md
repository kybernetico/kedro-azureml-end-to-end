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

A fresh subscription must have registered the resource providers listed in
[infra/README.md](infra/README.md). The endpoint needs four more than the
workspace: `Microsoft.PolicyInsights`, `Microsoft.Cdn`, `Microsoft.Compute` and
`Microsoft.Network`. Without them `az ml online-endpoint create` fails with
`SubscriptionNotRegistered` and the message names no provider.

Create the endpoint and the deployment:

```bash
ENDPOINT=claims-freq-<suffix>
az ml online-endpoint create -f azure/endpoint.yml --name "$ENDPOINT" --query provisioning_state -o tsv
CONNECTION=$(az monitor app-insights component show --app <app-insights-name> --query connectionString -o tsv)
az ml online-deployment create -f azure/deployment.yml --endpoint-name "$ENDPOINT" --all-traffic --set "environment_variables.APPLICATIONINSIGHTS_CONNECTION_STRING=$CONNECTION" --query provisioning_state -o tsv
```

The endpoint bills while it exists, also without requests. Keep it until you
have checked drift below, then delete it as described under "Tear down".

Send requests: a smoke test, then 20 requests of 200 rows each in the normal
window and 20 in the shifted one (`--shifted` simulates younger drivers, higher
bonus-malus, denser regions). The loops are not run in exactly this form; the
recorded walk-through used a script with the same requests. Note the time when
you switch from normal to shifted traffic: the drift check below selects the
windows by time.

```bash
uv run python -m claims_frequency.serving --rows 5 --seed 1 --out request.json
az ml online-endpoint invoke -n "$ENDPOINT" --request-file request.json
uv run python -m claims_frequency.serving --rows 200 --seed 1 --out request-normal.json
uv run python -m claims_frequency.serving --rows 200 --seed 1 --shifted --out request-shifted.json
date -u +%Y-%m-%dT%H:%M:%SZ
for i in $(seq 20); do az ml online-endpoint invoke -n "$ENDPOINT" --request-file request-normal.json > /dev/null; done
date -u +%Y-%m-%dT%H:%M:%SZ
for i in $(seq 20); do az ml online-endpoint invoke -n "$ENDPOINT" --request-file request-shifted.json > /dev/null; done
date -u +%Y-%m-%dT%H:%M:%SZ
```

Query Application Insights (rows arrive after about a minute):

```bash
az monitor app-insights query --app <app-insights-name> --analytics-query "$(cat azure/queries/requests.kql)" --query "tables[0].rows"
```

`REQUEST_ID` is the value of the response header `x-request-id`;
`az ml online-endpoint invoke` does not show headers, a plain HTTP call does.
The recorded walk-through confirmed the header with a plain HTTP call. The
curl below is not run in exactly this form:

```bash
TOKEN=$(az account get-access-token --resource https://ml.azure.com --query accessToken -o tsv)
SCORING_URI=$(az ml online-endpoint show -n "$ENDPOINT" --query scoring_uri -o tsv)
curl -s -D - -o /dev/null -X POST "$SCORING_URI" -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" --data @request.json | grep -i '^x-request-id'
REQUEST_ID=<the value printed above>
az monitor app-insights query --app <app-insights-name> --analytics-query "$(sed "s/<request-id>/$REQUEST_ID/" azure/queries/request.kql)" --query "tables[0].rows"
```

Without the connection string no telemetry arrives: the inference server
(1.6.1) only knows the instrumentation key, sends to the global ingestion
endpoint, and the exporter refuses the redirect to the regional one. The
container log then repeats `Refusing cross-origin redirect`. The connection
string is passed on the command line so that it stays out of the repository.
The inference server also writes every response body, that is, the
predictions, to Application Insights.

## Check drift

The deployment's data collector writes every request to the workspace storage
(`modelDataCollector/<endpoint>/blue/model_inputs/...`, one file per hour and
instance). Download that folder into `collected/` (git-ignored: the lines
contain the subscription id). Listing and downloading needed `--auth-mode key`
with the storage account of the workspace. The command is not run in exactly
this form:

```bash
az storage blob download-batch --account-name <storage-account> --auth-mode key --source azureml-blobstore-<id> --pattern "modelDataCollector/*/blue/model_inputs/*" --destination collected
```

Compare the two windows with the training data. Replace the times with the
ones you noted. The folder may hold later test requests too, so give both
bounds. The recorded run used these times; pointing `--collected` at the
`model_inputs` folder works with the code at tag `part-5` as well:

```bash
FOLDER=collected/modelDataCollector/claims-freq-<suffix>/blue/model_inputs
uv run python -m claims_frequency.drift --collected "$FOLDER" --since 2026-11-22T11:09:40Z --until 2026-11-22T11:11:26Z
uv run python -m claims_frequency.drift --collected "$FOLDER" --since 2026-11-22T11:11:26Z --until 2026-11-22T12:00:00Z
```

The output is the Jensen-Shannon distance per feature (0 is equal, 1 is
disjoint) against `azure/reference/train.parquet`, the `reference` output of
the training job (`az ml job download -n <job-name> --output-name reference`).
`--since` (included) and `--until` (excluded) select a time window. With the
shifted portfolio, `Area`, `BonusMalus`, `DrivAge` and `Density` reach 0.30 to
0.96. Unshifted traffic of 200 distinct rows still reaches 0.15 on `VehBrand`,
`Region` and `VehAge`: that is sampling noise, so judge a window against a
normal one, not against the threshold alone. Missing values in the collected
data count as a bin of their own; a reference with missing values is rejected.

`azure/monitor.yml` and `azure/data-reference.yml` define the same check as an
Azure ML model monitor. In November 2026 its run never started: the built-in
step `compute_feature_importances` requests Spark 3.4, which the service no
longer supports, and stays `Queued` whatever `runtime_version` says. The
files are kept for the day the service component is updated; they are not
verified beyond `az ml schedule create`.

```bash
az ml data create -f azure/data-reference.yml
az ml schedule create -f azure/monitor.yml --set create_monitor.monitoring_target.endpoint_deployment_id=azureml:$ENDPOINT:blue
az ml schedule trigger -n claims-frequency-drift
az ml schedule disable -n claims-frequency-drift
az ml schedule delete -n claims-frequency-drift
```

## Tear down

[azure/teardown.md](azure/teardown.md) lists the exact order: endpoint
(`az ml online-endpoint delete -n "$ENDPOINT" --yes --no-wait`) and
schedule first, then the infrastructure, then the soft-deleted leftovers.

## Licence

MIT. See [LICENSE](LICENSE).
