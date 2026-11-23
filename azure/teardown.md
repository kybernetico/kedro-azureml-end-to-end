# Tear down

Everything below was run in this order in November 2026. `<prefix>` is the
prefix from your parameter file, `<suffix>` the generated suffix of the
storage account and the key vault.

## 1. Stop what bills per hour

```bash
az ml schedule disable -n claims-frequency-drift
az ml schedule delete -n claims-frequency-drift
az ml online-endpoint delete -n "$ENDPOINT" --yes
az ml online-endpoint list --query "[].name" -o tsv
az ml schedule list --query "[].name" -o tsv
```

Both lists must be empty. A schedule must be disabled before it can be
deleted, and `az ml schedule delete` has no `--yes`. The compute cluster
scales to zero nodes by itself.

If you want to keep the collected requests, download
`modelDataCollector/` from the workspace blob container
(`azureml-blobstore-<id>`) before the next step.

## 2. Remove the infrastructure

With OpenTofu:

```bash
cd infra/tofu
tofu destroy
```

With Bicep there is no destroy command. Delete in this order:

```bash
az ml workspace delete -n mlw-<prefix> -g rg-<prefix> --permanently-delete --all-resources --yes
az group delete -n rg-<prefix> --yes
az keyvault purge -n kv-<prefix><suffix>
az consumption budget delete --budget-name budget-<prefix> -g rg-<prefix>
az deployment sub delete -n <deployment-name>
```

- `--all-resources` also deletes the storage account, the container registry,
  the key vault and Application Insights. `--permanently-delete` skips the
  soft delete of the workspace.
- The key vault is only soft-deleted until `az keyvault purge`. Until then
  its name is taken.
- The budget survives the deletion of its resource group. Delete it
  explicitly, or it stays in the list.
- `az deployment sub delete` removes the deployment record; it deletes no
  resources.

## 3. Check

```bash
az group exists -n rg-<prefix>
az keyvault list-deleted --query "[].name" -o tsv
az consumption budget list --query "[].name" -o tsv
```

Expected: `false`, then two empty lists.

The Log Analytics workspace stays soft-deleted for 14 days. It costs nothing,
and a new deployment with the same name recovers it. To avoid that, delete it
with `az monitor log-analytics workspace delete --force` before the resource
group goes (this one command was not run here).

If you set CLI defaults for the walk-through, clear them:

```bash
az configure --defaults group= workspace=
```
