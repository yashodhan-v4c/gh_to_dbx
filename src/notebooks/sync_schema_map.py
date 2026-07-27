# Databricks notebook source
# MAGIC %md
# MAGIC # sync_schema_map
# MAGIC Clones the source repo at a specific commit/ref, locates the static
# MAGIC `schema_map.json` file, and copies it into a Unity Catalog volume.
# MAGIC
# MAGIC Triggered by GitHub Actions on every merge to `main` that touches
# MAGIC `schema_map.json`. Parameters are passed in via job parameters /
# MAGIC `databricks bundle run --params`.

# COMMAND ----------

dbutils.widgets.text("git_url", "", "Git URL")
dbutils.widgets.text("git_ref", "main", "Git ref (branch or commit SHA)")
dbutils.widgets.text("repo_schema_map_path", "schemas/schema_map.json", "Path to schema_map.json in repo")
dbutils.widgets.text("volume_target_path", "", "Destination path in UC volume")

git_url = dbutils.widgets.get("git_url")
git_ref = dbutils.widgets.get("git_ref")
repo_schema_map_path = dbutils.widgets.get("repo_schema_map_path")
volume_target_path = dbutils.widgets.get("volume_target_path")

assert git_url, "git_url parameter is required"
assert volume_target_path, "volume_target_path parameter is required"

print(f"git_url               = {git_url}")
print(f"git_ref                = {git_ref}")
print(f"repo_schema_map_path   = {repo_schema_map_path}")
print(f"volume_target_path     = {volume_target_path}")

# COMMAND ----------

import hashlib
import os
import shutil
import subprocess
import tempfile


def sh(cmd: list[str], cwd: str | None = None) -> str:
    """Run a shell command, raising with combined output on failure."""
    result = subprocess.run(
        cmd, cwd=cwd, capture_output=True, text=True
    )
    if result.returncode != 0:
        raise RuntimeError(
            f"Command failed: {' '.join(cmd)}\n"
            f"stdout: {result.stdout}\nstderr: {result.stderr}"
        )
    return result.stdout


def file_sha256(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(8192), b""):
            h.update(chunk)
    return h.hexdigest()


# COMMAND ----------

with tempfile.TemporaryDirectory(prefix="schema_map_sync_") as clone_dir:
    print(f"Cloning {git_url} into {clone_dir} ...")

    # Shallow clone, then fetch+checkout the exact ref/SHA. A plain
    # `git clone --branch <sha>` doesn't work for arbitrary commit SHAs on
    # all providers, so we clone default branch shallow-ly, then fetch the
    # specific ref to be safe whether it's a branch name or a commit SHA.
    sh(["git", "clone", "--filter=blob:none", git_url, clone_dir])
    sh(["git", "fetch", "--depth", "1", "origin", git_ref], cwd=clone_dir)
    sh(["git", "checkout", "FETCH_HEAD"], cwd=clone_dir)

    checked_out_sha = sh(["git", "rev-parse", "HEAD"], cwd=clone_dir).strip()
    print(f"Checked out commit: {checked_out_sha}")

    source_file = os.path.join(clone_dir, repo_schema_map_path)
    if not os.path.isfile(source_file):
        raise FileNotFoundError(
            f"Expected {repo_schema_map_path} at {source_file}, but it was not found "
            f"after checking out {git_ref} ({checked_out_sha})."
        )

    new_hash = file_sha256(source_file)
    print(f"Source file: {source_file}")
    print(f"Source file sha256: {new_hash}")

    # Diagnostic: compare against whatever is currently in the volume, if
    # anything, purely for a clearer job log — this does not affect behavior.
    if os.path.isfile(volume_target_path):
        old_hash = file_sha256(volume_target_path)
        print(f"Existing volume file sha256: {old_hash}")
        if old_hash == new_hash:
            print("Note: content is unchanged from what's already in the volume.")
    else:
        print("No existing file at destination — this will be a new write.")

    os.makedirs(os.path.dirname(volume_target_path), exist_ok=True)
    shutil.copyfile(source_file, volume_target_path)

    print(f"Copied {repo_schema_map_path} -> {volume_target_path}")
    print(f"Done. Commit {checked_out_sha} is now live in the volume.")

# COMMAND ----------

dbutils.notebook.exit("OK")
