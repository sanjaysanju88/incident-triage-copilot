# Database Deadlocks

## Symptoms
- Deadlocks are occurring with regular frequency.
- The error message " deadlock detected" is shown in the logs.
- Some operations are taking an excessively long time to complete.
- The database is not responding to queries.

## Likely causes
- Insufficient isolation level or locking mechanisms.
- Inefficient indexing or query optimization.
- High contention on shared resources.
- Inadequate logging and monitoring.

## Diagnosis steps
1. Check the database logs for recent deadlock occurrences.
2. Review the SQL statements causing deadlocks.
3. Inspect the database schema and indexes for potential bottlenecks.
4. Monitor the database's performance and wait times.

## Distinguishing evidence
Look for deadlock detected, SQLSTATE 40P01, a lock cycle and a victim transaction.

## Fix
- Adjust the isolation level to reduce contention.
- Optimize queries to reduce locking requirements.
- Implement row-level locking or other contention-reducing mechanisms.
- Re-index the database to improve query performance.

## Rollback / risk
- Restarting the database may lose unsaved work.
- Raising the isolation level can introduce inconsistencies.
- Requires human approval before any changes to the database configuration.
