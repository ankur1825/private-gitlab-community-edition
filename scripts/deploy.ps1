param(
  [string]$Release = "gitlab",
  [string]$Namespace = "horizon-relevance-dev",
  [string]$Values = ".\helm\gitlab-values.eks.yaml",
  [string]$ChartVersion = "8.11.8"
)

$ErrorActionPreference = "Stop"

kubectl apply -f .\k8s\namespace.yaml

helm repo add gitlab https://charts.gitlab.io/
helm repo update gitlab

helm upgrade --install $Release gitlab/gitlab `
  --namespace $Namespace `
  --values $Values `
  --version $ChartVersion `
  --timeout 30m

Write-Host "GitLab deployment submitted. Watch status with:"
Write-Host "kubectl -n $Namespace get pods"
