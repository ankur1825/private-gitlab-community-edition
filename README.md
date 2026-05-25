# Horizon Relevance GitLab CE on EKS

This repository contains the deployment baseline for running GitLab Community Edition on EKS with OpenLDAP authentication and a CE-compatible LDAP group access sync.

GitLab CE supports LDAP authentication. Native LDAP group synchronization into GitLab groups is a paid GitLab feature, so this repository includes a small API-based sync utility that maps Horizon Relevance LDAP groups to GitLab groups/projects.

## Target

```text
URL:        https://git.horizonrelevance.com
Namespace:  gitlab
Edition:    GitLab Community Edition
Chart:      gitlab/gitlab 8.11.8 for the dev self-contained deployment
Auth:       OpenLDAP
Platform:   Amazon EKS
```

## LDAP Groups

| LDAP group | GitLab use | Access |
| --- | --- | --- |
| `horizon-platform-admins` | Platform administrators | Owner/Admin |
| `horizon-developers` | Developers | Developer |
| `horizon-qa` | QA users | Reporter |
| `horizon-release-managers` | Release managers | Maintainer |
| `horizon-viewers` | Read-only users | Guest |

## Repository Layout

```text
helm/
  gitlab-values.eks.yaml          GitLab Helm values for EKS
k8s/
  namespace.yaml                  Dedicated namespace
  secrets.example.yaml            Secret templates
  networkpolicy.yaml              Baseline network policy
  ldap-access-sync-cronjob.yaml   Optional recurring LDAP -> GitLab access sync
scripts/
  deploy.ps1                      Helm deployment helper
  create-sync-configmap.ps1       Creates the CronJob script ConfigMap
  sync_ldap_gitlab_access.py      LDAP -> GitLab API sync utility
  requirements.txt                Python dependencies for the sync utility
docs/
  OPERATIONS.md                   Deployment and operations runbook
```

## Deploy

1. Create external AWS dependencies:
   - Amazon RDS PostgreSQL
   - Amazon ElastiCache Redis
   - S3 buckets for GitLab object storage and backups
   - TLS certificate for `git.horizonrelevance.com`

2. Create Kubernetes secrets from `k8s/secrets.example.yaml`.

3. Install GitLab:

   ```powershell
   .\scripts\deploy.ps1 -Release gitlab -Namespace gitlab -Values .\helm\gitlab-values.eks.yaml
   ```

4. Configure DNS:

   ```text
   git.horizonrelevance.com -> GitLab ingress/load balancer
   ```

5. After users log in once through LDAP, run or schedule the access sync utility.

## Security Defaults

- GitLab CE only.
- Public sign-up disabled.
- LDAP enabled.
- LDAP users automatically created on first sign-in.
- `horizon-platform-admins` is the only LDAP admin group.
- External PostgreSQL, Redis, and S3 are expected for production.
- Repositories should be private by default.
- Branch protection should be applied to `main`, `release/*`, and `prod/*`.

## Important CE Limitation

GitLab CE does not include full LDAP group synchronization. The included sync utility is intentionally explicit: it reads LDAP groups and updates GitLab group/project membership through the GitLab API. Keep the GitLab admin token in Kubernetes Secrets or AWS Secrets Manager, not in Git.
