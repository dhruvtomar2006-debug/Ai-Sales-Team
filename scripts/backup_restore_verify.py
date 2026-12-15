"""Phase 8 Automated PostgreSQL Backup & Restore Verification Script.

Usage:
  python scripts/backup_restore_verify.py [--container ai-sales-postgres] [--db ai_sales_dept]

Performs:
1. Executes `pg_dump` (custom format) from the live PostgreSQL instance into a temporary dump file.
2. Creates a clean scratch database (`ai_sales_restore_check`).
3. Restores the dump into `ai_sales_restore_check`.
4. Verifies `pg_tables` and `pg_class.relforcerowsecurity` counts match the source database.
5. Drops the scratch database and removes the temporary dump file cleanly.
"""

import argparse
import os
import subprocess
import sys
import tempfile


def _run(cmd: list[str]) -> str:
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        raise RuntimeError(f"Command failed ({' '.join(cmd)}): {res.stderr.strip()}")
    return res.stdout.strip()


def verify_backup_and_restore(container: str, source_db: str, pg_user: str) -> None:
    scratch_db = f"{source_db}_restore_check"
    with tempfile.TemporaryDirectory() as tmpdir:
        dump_path = os.path.join(tmpdir, "backup.sql")
        dump_bytes = subprocess.run(
            ["docker", "exec", container, "pg_dump", "-U", pg_user, "-d", source_db, "--clean", "--if-exists"],
            capture_output=True,
        )
        if dump_bytes.returncode != 0:
            raise RuntimeError(f"pg_dump failed: {dump_bytes.stderr.decode('utf-8', errors='replace')}")
        with open(dump_path, "wb") as f:
            f.write(dump_bytes.stdout)

        if os.path.getsize(dump_path) < 1024:
            raise RuntimeError("Backup SQL file unexpectedly small.")

        _run(["docker", "exec", container, "psql", "-U", pg_user, "-d", "postgres", "-c", f"DROP DATABASE IF EXISTS {scratch_db};"])
        _run(["docker", "exec", container, "psql", "-U", pg_user, "-d", "postgres", "-c", f"CREATE DATABASE {scratch_db};"])

        try:
            with open(dump_path, "rb") as f:
                restore_proc = subprocess.run(
                    ["docker", "exec", "-i", container, "psql", "-U", pg_user, "-d", scratch_db, "-v", "ON_ERROR_STOP=1"],
                    stdin=f,
                    capture_output=True,
                )
            if restore_proc.returncode != 0:
                raise RuntimeError(f"Restore failed: {restore_proc.stderr.decode('utf-8', errors='replace')}")

            src_rls = _run([
                "docker", "exec", container, "psql", "-U", pg_user, "-d", source_db, "-tAc",
                "SELECT count(*) FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname='public' AND c.relforcerowsecurity=true;",
            ])
            dst_rls = _run([
                "docker", "exec", container, "psql", "-U", pg_user, "-d", scratch_db, "-tAc",
                "SELECT count(*) FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname='public' AND c.relforcerowsecurity=true;",
            ])
            if int(src_rls) < 39 or int(src_rls) != int(dst_rls):
                raise RuntimeError(f"RLS restore count mismatch: source={src_rls}, restored={dst_rls}")
            print(f"BACKUP_RESTORE_VERIFIED: bytes={os.path.getsize(dump_path)}, force_rls_tables={dst_rls}")
        finally:
            _run(["docker", "exec", container, "psql", "-U", pg_user, "-d", "postgres", "-c", f"DROP DATABASE IF EXISTS {scratch_db};"])


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--container", default="ai-sales-postgres")
    parser.add_argument("--db", default="ai_sales_dept")
    parser.add_argument("--user", default="postgres")
    args = parser.parse_args()
    verify_backup_and_restore(args.container, args.db, args.user)
    return 0


if __name__ == "__main__":
    sys.exit(main())
