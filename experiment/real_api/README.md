# Extension E: Real-API Validation

This folder repeats the core experiment against two real services that have
published broken object level authorization (BOLA) flaws, to check that the
testbed findings hold on real software. Each service is run **locally, in
Docker, bound to `127.0.0.1`**, in a vulnerable version and the version that
fixed the flaw. Nothing outside the local machine is touched.

Only run these scripts against instances you have started yourself.

## What is measured

For each service the script creates an attacker account and a victim account,
gives the victim one object to own, downloads the live OpenAPI/Swagger
specification, builds the complete specification plus the five degraded copies
using the same `experiment/degrade_spec.py` code as the main experiment, and
runs the reference tester's decision procedure against the live API with id
collection (harvest) off and on. A detection is a confirmed read by the
attacker of an object it does not own.

## Services

| Service | CVE | Ids | Vulnerable / fixed | Affected routes |
|---|---|---|---|---|
| Langflow | CVE-2026-34046 | UUID | 1.5.0 / 1.5.1 | 1 (read one flow) |
| Gitea | CVE-2026-97859 | username (string) | 1.27.2 / 1.27.3 | 6 user routes |

## Reproduce

Requires Docker and `pip install requests`.

### Langflow

```
docker run -d --name lf -p 127.0.0.1:7860:7860 \
  -e LANGFLOW_AUTO_LOGIN=false -e LANGFLOW_SUPERUSER=admin \
  -e LANGFLOW_SUPERUSER_PASSWORD=admin12345 -e LANGFLOW_SECRET_KEY=ext-e-secret \
  -e LANGFLOW_NEW_USER_IS_ACTIVE=true langflowai/langflow:1.5.0
# wait ~90s, then from the repository root:
python experiment/real_api/run_langflow.py --version 1.5.0
# replace the container with langflowai/langflow:1.5.1 and rerun with --version 1.5.1
```

### Gitea

```
docker run -d --name gitea -p 127.0.0.1:3000:3000 \
  -e GITEA__security__INSTALL_LOCK=true -e GITEA__database__DB_TYPE=sqlite3 \
  gitea/gitea:1.27.2
# wait ~30s, then create the admin:
docker exec -u git gitea gitea admin user create --username adminx \
  --password "Admin12345!" --email admin@ext.local --admin --must-change-password=false
python experiment/real_api/run_gitea.py --version 1.27.2
# replace the container with gitea/gitea:1.27.3 and rerun with --version 1.27.3
```

## Results

Written to `results/real_api/langflow_results.csv` and `gitea_results.csv`.
Both confirm the testbed pattern: blind guessing never succeeds on the
non-integer ids, id collection restores detection on every degraded copy except
the one that removes the endpoint, and the patched versions leak nothing. The
dissertation reports this in Section 6.6 and Appendix C.
