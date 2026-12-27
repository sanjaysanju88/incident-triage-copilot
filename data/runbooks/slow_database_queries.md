# Slow Database Queries

## Symptoms
- Average query execution time exceeds 1 second.
- Query latency increases with the number of concurrent users.
- Error rate on database endpoints climbs.
- Slow query logs fill up the file system.

## Likely causes
- Inefficient database indexing.
- Unoptimized SQL queries or code paths.
- High CPU usage due to resource-intensive queries.
- Disk space issues causing slow log rotation.

## Diagnosis steps
1. Check query execution time and latency for each endpoint.
2. Analyze slow query logs to identify problematic queries.
3. Check database indexing and statistics for consistency.
4. Monitor CPU and memory usage on the database hosts.
5. Check disk space and log rotation configuration.

## Distinguishing evidence
Check slow query logs, execution plans and rows scanned for a specific database statement.

## Fix
- Reindex tables to improve query performance.
- Optimize SQL queries or code paths using profiling tools.
- Increase CPU resources or optimize resource-intensive queries.
- Adjust log rotation settings to prevent disk space issues.

## Rollback / risk
- Reindexing can temporarily slow down database performance.
- Optimizing queries may require significant changes to code.
- Scaling CPU resources can increase power consumption.
- Requires human approval before any changes to indexing or query optimization.
