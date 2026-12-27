# Database Connection Pool Exhausted

## Symptoms
- Errors such as "connection pool exhausted", "timeout waiting for connection" or "too many connections".
- API latency (p95) rises sharply while CPU usage stays low.
- Error rate climbs on endpoints that read or write the database.

## Likely causes
- A traffic spike that exceeds the configured pool size.
- Connection leaks: code paths that open connections and never release them.
- Slow queries holding connections for too long.
- A recent deploy that lowered the pool size or raised the number of app replicas.

## Diagnosis steps
1. Check active versus idle connections in the database (for Postgres, query `pg_stat_activity`).
2. Look for long-running queries and note which service owns them.
3. Compare the pool size setting with the number of running replicas.
4. Check whether the problem began right after a deploy or config change.

## Distinguishing evidence
Check whether active connections reach pool size, idle connections reach zero and acquisition times out.

## Fix
- Restart the affected service to release leaked connections (short-term relief).
- Kill queries that have run longer than the agreed threshold.
- Increase the pool size only if the database has spare capacity.
- Open a ticket to fix the leak or add an index for the slow query.

## Rollback / risk
- Restarting drops in-flight requests, so do it one replica at a time.
- Raising the pool size can overload the database. Always check the database connection limit first.
- Requires human approval before any restart or query kill.