# schema-map-sync (DABs POC)

Automatically copies `schema_map.json` into a Databricks Unity Catalog volume
whenever a PR touching that file is merged into `main`.

## How it works

1. GitHub Actions (`.github/workflows/sync-schema-map.yml`) triggers on PR
   merge to `main`, filtered to only run when `schema_map.json` changed.
2. It deploys this DABs bundle (`databricks bundle deploy`), which pushes the
   job definition and notebook to your Databricks workspace.
3. It then runs the job (`databricks bundle run schema_map_sync_job`),
   passing the merged commit SHA as `git_ref`.
4. The job's notebook (`src/notebooks/sync_schema_map.py`) clones the repo at
   that exact commit, locates `schema_map.json`, and copies it into the
   configured volume path.

## Placeholders to fill in before first deploy

| Location | Placeholder | What to set it to |
|---|---|---|
| `databricks.yml` | `volume_target_path` default | Real `/Volumes/<catalog>/<schema>/<volume>/schema_map.json` path |
| `databricks.yml` | `git_url` default | HTTPS clone URL of this repo |
| `databricks.yml` | `targets.dev.workspace.host` | Your Databricks workspace URL |
| `resources/schema_map_sync_job.yml` | `node_type_id` | A node type valid for your cloud (AWS/Azure/GCP) |
| `resources/schema_map_sync_job.yml` | `email_notifications.on_failure` | Real alert email |
| GitHub repo secrets | `DATABRICKS_HOST`, `DATABRICKS_TOKEN` | POC auth — a workspace PAT. Replace with OIDC/service-principal auth before production use. |

## Notes / known POC limitations

- **Auth**: uses a personal access token via GitHub secrets. Fine for a POC;
  swap for OIDC or a service-principal token before this is relied on.
- **Single file, static path**: assumes `schema_map.json` lives at a fixed
  path in the repo (`repo_schema_map_path` variable, default `schema_map.json`
  at repo root — update if it's actually nested).
- **Cluster**: job cluster spins up fresh per run (`num_workers: 0`,
  single-node) since this task does no distributed compute — just a git
  clone and a file copy. Expect ~1-3 min of cluster startup overhead per run;
  fine at ~10 runs/week, but consider a pool or serverless compute if this
  frequency grows a lot.
- **Scaling to 10 files / 5 jobs**: this bundle is intentionally scoped to
  one file/one job. When you're ready to generalize, the natural extension
  is parameterizing `repo_schema_map_path` / `volume_target_path` per file
  and either (a) adding more job resources following this same pattern, or
  (b) using a `for_each_task` over a list of file/destination pairs in a
  single job.
