# Azure infrastructure

Everything the tutorial needs on Azure ML, written twice: OpenTofu (`infra/tofu`)
and Bicep (`infra/bicep`). Use one of the two, not both.

## What gets created

All in one resource group `rg-<prefix>` (default prefix `kedroe2e`, region `westeurope`):

- a monthly budget on the resource group (default 25 EUR) that e-mails you at
  50 %, 80 % and 100 % actual and 100 % forecast spend
- storage account, Key Vault, Log Analytics workspace, Application Insights,
  container registry (Basic)
- Azure ML workspace `mlw-<prefix>` wired to the five above
- compute cluster `cpu-cluster` (`Standard_DS3_v2`, 0 to 1 nodes, scales down after 120 s idle)

## Cost when idle

The cluster has no node while no job runs, so it costs nothing. What remains is
the Basic registry and the storage account: a few cents per day. The budget only
alerts, it does not stop anything. Tear down when you are done.

## Subscription

Log in with `az login`, then export the subscription id into your shell. It
stays in the environment and is never written to a file:

```bash
export ARM_SUBSCRIPTION_ID=$(az account show --query id -o tsv)
```

## OpenTofu

```bash
cd infra/tofu
cp terraform.tfvars.example terraform.tfvars   # set alert_email
tofu init
tofu apply
```

Teardown: `tofu destroy`. Key Vault and workspace are purged on destroy, so the
names are free again. State is local (`terraform.tfstate`, git-ignored); keep it
until you have destroyed.

## Bicep

```bash
cd infra/bicep
cp main.bicepparam.example main.bicepparam   # git-ignored, set alertEmail
az deployment sub create --location westeurope --parameters main.bicepparam --template-file main.bicep
```

The Bicep module creates the same resources as the OpenTofu one. The unique
suffix of the storage account, Key Vault and registry names differs by
construction: Bicep derives it from the subscription id and resource group name
(`uniqueString`), OpenTofu draws a random string. So the suffix is stable per
subscription here, and differs from the OpenTofu one.

Teardown. Bicep does not purge, so Key Vault and workspace stay soft-deleted
after the group is gone and block reuse of their names. Delete the workspace
permanently first, then the group, then purge the vault:

```bash
az ml workspace delete --name mlw-kedroe2e --resource-group rg-kedroe2e --permanently-delete --all-resources --yes
az group delete --name rg-kedroe2e --yes
az keyvault list-deleted --query "[].name" -o tsv        # find the soft-deleted vault
az keyvault purge --name kv-<suffix>                      # name from the line above
```

`--all-resources` also deletes the storage account, Key Vault, registry and
Application Insights, so the group delete only removes what is left. The Key
Vault ends up soft-deleted, which is why the purge is needed. The CLI cannot list
soft-deleted workspaces: check the portal under Azure Machine Learning, "Manage
deleted workspaces". If you deleted the group first, purge the workspace there.

Either way, the Log Analytics workspace stays soft-deleted for 14 days
(`az monitor log-analytics workspace list-deleted-workspaces`). It costs nothing
and does not block a new deployment: creating the same name in the same group
recovers it.

Running the deployment a second time succeeds and leaves the resource list
unchanged. `az deployment sub what-if` still reports `Modify` on most resources;
that is default properties Azure fills in, not drift.
