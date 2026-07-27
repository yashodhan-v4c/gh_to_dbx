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

## Configured values

| Location | Setting | Value |
|---|---|---|
| `databricks.yml` | `volume_target_path` | `/Volumes/everpure_poc/razor/landing/schema_map.json` |
| `databricks.yml` | `git_url` | `https://github.com/yashodhan-v4c/gh_to_dbx.git` (public) |
| `databricks.yml` | `targets.dev.workspace.host` | `https://dbc-ab15121f-9c5f.cloud.databricks.com` |
| `resources/schema_map_sync_job.yml` | `node_type_id` | `i3.xlarge` (AWS) |
| `resources/schema_map_sync_job.yml` | `email_notifications.on_failure` | `yashodhan.s.talekar@v4c.ai` |

## Still required before the first run

These are the only two things not baked into the repo:

1. **GitHub repo secrets** — `DATABRICKS_HOST` (same host as above) and
   `DATABRICKS_TOKEN` (a workspace PAT). Without these the Actions run fails at
   `databricks bundle validate`.
2. **`schema_map.json` must exist at repo root.** Nothing syncs until it does —
   the workflow's `paths` filter only matches that exact path, so no PR can
   trigger it and the notebook would raise `FileNotFoundError` if forced.
3. **The target volume must already exist.** The notebook creates
   directories inside a volume but cannot create the volume itself:
   `CREATE VOLUME IF NOT EXISTS everpure_poc.razor.landing;`

## Notes / known POC limitations

- **Auth**: uses a personal access token via GitHub secrets. Fine for a POC;
  swap for OIDC or a service-principal token before this is relied on.
- **Single file, static path**: assumes `schema_map.json` lives at a fixed
  path in the repo (`repo_schema_map_path` variable, default `schema_map.json`
  at repo root — update if it's actually nested).
- **Cluster**: job cluster spins up fresh per run (single-node: `num_workers: 0`
  plus the `spark.master: local[*]` / `ResourceClass: SingleNode` settings that
  Databricks requires alongside it) since this task does no distributed compute
  — just a git clone and a file copy. Expect ~1-3 min of cluster startup
  overhead per run; fine at ~10 runs/week, but consider a pool or serverless
  compute if this frequency grows a lot.
- **Volume writes need `SINGLE_USER` access mode**, which is set. Writing to
  `/Volumes/...` through the local filesystem (`shutil.copyfile`) is not
  supported on shared-access-mode clusters.
- **Scaling to 10 files / 5 jobs**: this bundle is intentionally scoped to
  one file/one job. When you're ready to generalize, the natural extension
  is parameterizing `repo_schema_map_path` / `volume_target_path` per file
  and either (a) adding more job resources following this same pattern, or
  (b) using a `for_each_task` over a list of file/destination pairs in a
  single job.
