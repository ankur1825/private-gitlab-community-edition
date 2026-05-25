# GitLab CE on EKS Operations

## Prerequisites

- EKS cluster with AWS Load Balancer Controller.
- Encrypted `gp3` storage class.
- External RDS PostgreSQL.
- External ElastiCache Redis.
- S3 buckets for object storage and backups.
- DNS zone for `horizonrelevance.com`.
- TLS certificate for `git.horizonrelevance.com`.
- OpenLDAP reachable from the `gitlab` namespace.

GitLab's official Helm chart documentation says production deployments should use external PostgreSQL, Redis, and object storage. The values in this repository follow that model.

## Secrets

Copy `k8s/secrets.example.yaml` to a private working file and replace every `REPLACE_WITH_*` value.

Do not commit real secrets.

Recommended production path:

```text
AWS Secrets Manager
-> External Secrets Operator
-> Kubernetes Secret in gitlab namespace
```

## Install

```powershell
kubectl apply -f .\k8s\namespace.yaml
kubectl apply -f .\k8s\secrets.private.yaml
kubectl apply -f .\k8s\networkpolicy.yaml
.\scripts\deploy.ps1
```

## LDAP Login

The Helm values configure:

```text
LDAP host: openldap.horizon-relevance-dev.svc.cluster.local
Users:     ou=Users,dc=horizonrelevance,dc=local
Groups:    ou=Groups,dc=horizonrelevance,dc=local
Admins:    horizon-platform-admins
```

Users must sign in once before the CE sync utility can assign GitLab group memberships, because GitLab creates LDAP-backed local users on first login.

## CE Access Sync

Run locally:

```powershell
pip install -r .\scripts\requirements.txt
$env:GITLAB_URL = "https://git.horizonrelevance.com"
$env:GITLAB_TOKEN = "<gitlab-admin-token>"
$env:LDAP_URI = "ldap://openldap.horizon-relevance-dev.svc.cluster.local:389"
$env:LDAP_BIND_DN = "cn=gitlab-bind,ou=Users,dc=horizonrelevance,dc=local"
$env:LDAP_BIND_PASSWORD = "<ldap-bind-password>"
$env:LDAP_USER_BASE_DN = "ou=Users,dc=horizonrelevance,dc=local"
$env:LDAP_GROUP_BASE_DN = "ou=Groups,dc=horizonrelevance,dc=local"
$env:GITLAB_ROOT_GROUP = "horizon-relevance"
$env:GITLAB_PROJECT_PATHS = "horizon-relevance/jenkins-shared-library"
python .\scripts\sync_ldap_gitlab_access.py
```

Or schedule it inside EKS:

```powershell
.\scripts\create-sync-configmap.ps1
kubectl apply -f .\k8s\ldap-access-sync-cronjob.yaml
```

## Access Model

| GitLab role | Horizon use |
| --- | --- |
| Guest | View issues and limited project metadata. Use for read-only viewers only where Guest is enough. |
| Reporter | Clone/pull code and read CI/job output. Good for QA read access. |
| Developer | Push branches, open merge requests, run pipelines. Good for engineers. |
| Maintainer | Manage branches, tags, releases, and merge controls. Good for release managers. |
| Owner | Full group administration. Restrict to platform admins. |

## Hardening Checklist

- Keep the GitLab ingress internal or VPN-protected where possible.
- Enforce HTTPS only.
- Keep RDS, Redis, Gitaly, and object storage private.
- Enable S3 bucket encryption, versioning, and lifecycle policies.
- Protect `main`, `release/*`, and `prod/*`.
- Restrict direct pushes to maintainers.
- Disable public project creation in Admin Area.
- Keep admin users minimal.
- Rotate the root password after bootstrap.
- Patch GitLab monthly or faster for critical CVEs.
- Test backup restore quarterly.
