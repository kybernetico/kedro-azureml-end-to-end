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
# copy the parameter file example to main.bicepparam (git-ignored), set alertEmail
az deployment sub create --location westeurope --parameters main.bicepparam --template-file main.bicep
```

Teardown: `az group delete --name rg-kedroe2e`. Bicep does not purge, so a deleted
Key Vault and workspace stay soft-deleted; purge them before reusing the names.
