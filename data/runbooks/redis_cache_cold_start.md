# Redis Cache Cold Start

## Symptoms
- API requests take longer than expected.
- Cache misses increase.
- Cache hit rate is lower than expected.
- Performance metrics (e.g., p95 latency) show a sharp spike.

## Likely causes
- Redis instance was restarted or restarted unexpectedly.
- Configuration changed (e.g., increased timeout, decreased maxmemory).
- No warm-up period or data was not preloaded.
- Downstream dependencies are slow or experiencing issues.

## Diagnosis steps
1. Check Redis instance status and memory usage.
2. Check the cache hit rate and miss rate.
3. Verify the configuration and ensure it's correct.
4. Check the performance metrics (e.g., p95 latency) to identify any spikes.
5. Check the Redis instance's startup time and warm-up period.

## Distinguishing evidence
Look for a sudden Redis cache miss spike after restart with increased origin traffic.

## Fix
- Run `redisadmin flushall` to clear the cache.
- Run `redisadmin flushdb` to clear the database.
- Run `redisadmin config set maxmemory <new_value>` to adjust the maxmemory setting.
- Run `redisadmin config set timeout <new_value>` to adjust the timeout setting.
- Run `redisadmin config set maxmemory-policy <new_value>` to adjust the maxmemory policy.

## Rollback / risk
- Requires human approval before any cache clearing or configuration changes.
- Requires human approval before any instance restarts.
- Requires human approval before any performance adjustments.
- Requires human approval before any warm-up period adjustments.
