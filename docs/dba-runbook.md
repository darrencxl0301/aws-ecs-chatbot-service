# Database Administration Runbook

PostgreSQL on Amazon RDS for the chatbot platform. This document is both the operating guide and the place where measured results are recorded.

> Every results table below starts as **TO MEASURE**. A number is only filled in after the drill has actually been run, and the raw output goes into `docs/evidence/`.

## 1. Instance configuration

| Setting | Dev value | Production design |
|---|---|---|
| Engine | PostgreSQL (recent major version with pgvector support) | Same |
| Instance class | Small burstable class | Sized from measured load |
| Storage | General purpose SSD, encrypted, storage autoscaling on | Same |
| Availability | Single-AZ | Multi-AZ |
| Network | Private subnets, not publicly accessible, `RDS-SG` allows 5432 from `ECS-SG` only | Same |
| Master credentials | RDS-managed secret in Secrets Manager | Same, with rotation |
| TLS | `rds.force_ssl = 1` | Same |
| Deletion protection | Off in dev so `terraform destroy` works | On |
| Maintenance window | Fixed low-traffic window; minor version upgrades enabled | Same, tested on a restored copy first |

Custom parameter group (never edit the default one)
- `shared_preload_libraries` includes `pg_stat_statements` (static parameter, needs a reboot)
- `log_min_duration_statement` set to capture slow queries
- `rds.force_ssl = 1`
- Extensions created by the migration: `vector`, `pg_stat_statements`

## 2. Roles and privileges

| Role | Used by | Privileges |
|---|---|---|
| Admin (RDS-managed master) | Migration task only | Owns schema, runs DDL, creates extensions and roles |
| `app_rw` | Running service | `SELECT, INSERT, UPDATE, DELETE` on application tables and `USAGE` on sequences. No DDL, no superuser features |
| `readonly` | Analysis and troubleshooting | `SELECT` only |

Verification (recorded as evidence): connect as `app_rw` and show that `CREATE TABLE`, `DROP TABLE` and `ALTER` are rejected, and that `readonly` cannot write.

## 3. Backup and recovery

**Policy (dev):** automated backups with 7-day retention (enables point-in-time recovery), plus a manual snapshot before every schema migration that is not purely additive. Optional second path: periodic `pg_dump` to S3 for logical, version-independent backups.

**Drill: point-in-time recovery**
1. Insert a known marker row set and note the exact time `T1`.
2. Simulate a mistake: run a destructive `DELETE` or `UPDATE` without a proper `WHERE` and note the time `T2`.
3. Restore to a **new** instance at a time just before `T2`.
4. Verify the marker rows are present and the damage is absent.
5. Record how long each step took, then delete the restored instance.

**Drill: snapshot restore**
1. Take a manual snapshot, restore it to a new instance, verify row counts and that the extension and roles exist.
2. Record timing, then delete the instance.

| Measurement | Result |
|---|---|
| Time from restore request to instance available (PITR) | **TO MEASURE** |
| Time from restore request to instance available (snapshot) | **TO MEASURE** |
| Data loss window observed (RPO) | **TO MEASURE** |
| Total time to verified recovery including repointing the app (RTO) | **TO MEASURE** |

Notes to record after the drill: what the restored instance does not inherit (for example parameter group and security group settings must be re-attached), and how the application is repointed.

## 4. Performance tuning

**Method**
- `scripts/seed_bench.py` generates a large synthetic dataset (many thousands of chunks with random embeddings, and a large `messages` table) so that differences are measurable. The dataset size and instance class are recorded with the results, because they limit what the benchmark can show.
- Use `EXPLAIN (ANALYZE, BUFFERS)` before and after each change; use `pg_stat_statements` and Performance Insights to find the slowest and most frequent queries first.

**Experiments**

| # | Query | Change | Before | After |
|---|---|---|---|---|
| 1 | Top-k vector similarity on `chunks` | Sequential scan vs HNSW index | **TO MEASURE** | **TO MEASURE** |
| 2 | Same query | `hnsw.ef_search` trade-off: latency vs recall (recall measured against exact search) | **TO MEASURE** | **TO MEASURE** |
| 3 | Latest messages for a session | Add composite index on `(session_id, created_at)` | **TO MEASURE** | **TO MEASURE** |
| 4 | Chunks by document | Index on `chunks(document_id)` and effect on delete cascades | **TO MEASURE** | **TO MEASURE** |
| 5 | Worst query found in `pg_stat_statements` | Rewrite or index, whichever the plan calls for | **TO MEASURE** | **TO MEASURE** |

Also record: index build time and size, `autovacuum` behaviour on the busiest table, and the effect of connection pool size on throughput.

## 5. Monitoring and alerting

| Alarm | Why |
|---|---|
| CPU utilisation high | Query load or missing index |
| Free storage space low | Growth, bloat, or runaway logging |
| Database connections high | Pool misconfiguration or too many tasks |
| Freeable memory low | Instance undersized; HNSW builds are memory hungry |
| Read/write latency high | Storage or workload problem |

Performance Insights is enabled; the dashboard has database panels next to the application and ALB panels. Slow-query logs go to CloudWatch Logs.

## 6. Routine operations

- **Schema change:** write a backward-compatible migration, test it on a restored copy, snapshot first if it is not purely additive, let the pipeline apply it.
- **Minor version upgrade:** rehearse on a restored copy, then apply in the maintenance window.
- **Credential rotation:** rotate the app credential in Secrets Manager and restart tasks; the master secret is managed by RDS.
- **Capacity review:** watch storage growth, connections and memory; resize the instance class when sustained load requires it.
- **Cleanup after drills:** delete restored instances and manual snapshots that are no longer needed.

## 7. Availability and disaster recovery design (not deployed)

- Multi-AZ for automatic failover within the region.
- Cross-region snapshot copy for regional disaster recovery.
- Read replica for reporting workloads if read load grows.
- Stated targets for RPO and RTO would be set from the measured drill results above.

## 8. Security checklist

- [ ] Not publicly accessible, private subnets only
- [ ] Security group allows 5432 from the application security group only
- [ ] Encryption at rest and TLS enforced
- [ ] Master password managed by RDS, never in code or Terraform state
- [ ] Application role has no DDL rights, verified
- [ ] Application and master secrets readable only by the identities that need them
- [ ] Backups enabled, restore tested
