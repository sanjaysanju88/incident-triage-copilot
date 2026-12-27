# High API Latency

## Symptoms
- p95 or p99 latency is well above the normal baseline (for example 2000 ms instead of 300 ms).
- Users report slow pages or timeouts.
- Error rate may be normal at first, then rise as timeouts begin.

## Likely causes
- A slow downstream dependency (database, cache, third-party API).
- A recent deploy that introduced an inefficient code path.
- Cache misses after a cache restart or eviction.
- Resource saturation: CPU, memory or network on the service hosts.

## Diagnosis steps
1. Check latency and error rate per endpoint to find which routes are slow.
2. Check CPU and memory on the service hosts.
3. Check the latency of each downstream dependency.
4. Compare the start time of the slowdown with the deploy history.
5. Check the cache hit rate.

## Distinguishing evidence
Compare p95 latency and upstream spans. Use this general guide when a more specific failure is unconfirmed.

## Fix
- If a deploy caused it, roll back to the last known good version.
- If the cache was cold, warm it and wait for the hit rate to recover.
- If a host is saturated, scale out the service.
- If a dependency is slow, follow that dependency's own runbook.

## Rollback / risk
- Rollbacks can reintroduce old bugs. Confirm the previous version is safe.
- Scaling out increases cost and database load.
- Requires human approval before any rollback or scaling action.