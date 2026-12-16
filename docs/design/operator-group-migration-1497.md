# Operator Group Number Preservation

RIZ-1497's migration rehearsal uses the existing PostgreSQL `operator_groups`
table from migration 0012. Migration 0020 adds `source_end` and `source_group_id`;
the existing `id` remains the independent local primary key. Native groups keep
both source columns NULL. The imported key is `(source_end, source_group_id)`.
Group names are not identity keys, and no source group number is generated.

The administrator list still displays GroupName, per the owner's corrected
real-site contract. The separate group directory displays GroupId and GroupName.
This migration does not change either UI.

## Explicit Snapshot

`tools/migrate_operator_groups.py` is a companion to the account-tree importer,
not an implicit new mode of it. It only accepts an explicit JSON snapshot:

```json
{
  "company_operator_groups": [{"GroupId": 91001, "GroupName": "qa-company"}],
  "operator_groups": [{"GroupId": 91001, "GroupName": "qa-agent"}]
}
```

Use `--end admin`, `--end agent`, or both. Every selected catalog must be present
and nonempty. The importer never materializes lazy sim seeds, infers an ID from
a name, or matches a native group by name. Group numbers must be positive signed
BIGINT values (integers or canonical decimal strings); duplicate numbers within
one end fail validation. The same number in different ends remains separate.
The snapshot's other fields, including any credentials, are ignored.

Default operation is a no-connection dry run:

```sh
python3 tools/migrate_operator_groups.py --state /absolute/synthetic.json --end admin
```

Apply only to an explicitly prepared local private rehearsal database, after its
normal migrations through 0020 have been applied:

```sh
python3 tools/migrate_operator_groups.py --state /absolute/synthetic.json \
  --end admin --end agent --apply --db daxin_rehearsal_groups \
  --socket-dir /absolute/private-socket-directory --port 55432
```

Apply is one transaction, including exact code/name reconciliation under a table
lock. Reruns preserve local group IDs and creation timestamps. A changed name
updates only the matching source key. Existing imported rows in a selected end
that are absent from the snapshot cause rollback, not deletion. Native rows and
unselected ends are not changed. Reports contain counts and outcomes, not rows,
names, source numbers, SQL, or database error details.

The existing account-tree importer is unchanged; call each companion explicitly.
These are separate transactions, not a claim of atomic full-business migration.
This round does not apply any schema or data to shared databases.

## Reproduction

Freeze a commit and export it to a clean directory. From that export:

```sh
python3 tools/run_loopback.py python3 tests/test_operator_group_migration.py
python3 tools/run_loopback.py python3 tools/verify_operator_group_migration_1497.py \
  --out /absolute/new-evidence-directory
```

The second command requires local PostgreSQL binaries and root/runuser for its
new temporary postgres-owned cluster. It uses no shared socket, TCP listener,
service, account, runtime state, or credential. It applies all committed schemas,
imports synthetic company/agent catalogs, verifies idempotence and rollback,
and compares a private dump/restore. The private server stops before its own
temporary files are cleaned up.

## Deliberately Not Claimed

- No real-site group-number generation rule is inferred.
- No operators, passwords, privileges, or authentication behavior are migrated.
  Existing operator foreign references and privilege rows are verified unchanged.
- Source IDs are retained for future association work; this does not implement
  Go administrator endpoints or switch any read path from sim to Go.
- `source_end` distinguishes the current company/agent snapshots, not multiple
  independent upstream tenants. Cross-tenant identity requires separate evidence
  and design before expanding this importer.
- No current real-site row counts or real-data migration are verified.
