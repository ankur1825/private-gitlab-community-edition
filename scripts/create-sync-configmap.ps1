param(
  [string]$Namespace = "horizon-relevance-dev",
  [string]$ScriptPath = ".\scripts\sync_ldap_gitlab_access.py"
)

$ErrorActionPreference = "Stop"

kubectl -n $Namespace create configmap gitlab-ldap-access-sync-script `
  --from-file=sync_ldap_gitlab_access.py=$ScriptPath `
  --dry-run=client `
  -o yaml |
  kubectl apply -f -

Write-Host "Created or updated ConfigMap gitlab-ldap-access-sync-script in namespace $Namespace."
