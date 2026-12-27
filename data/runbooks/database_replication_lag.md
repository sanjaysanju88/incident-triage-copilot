# Database Replication Lag

## Symptoms
- Database writes are delayed by more than 1 minute.
- Reads from the primary database are slower than expected.
- Replication lag is above the agreed threshold (e.g., 5 seconds).
- Writes to the secondary database are not being replicated in time.

## Likely causes
- Network issues between the primary and secondary databases.
- Primary database is under heavy load or has high latency.
- Secondary database is under maintenance or has low resources.
- Replication lag threshold is too high.

## Diagnosis steps
1. Check network latency between primary and secondary databases.
2. Monitor primary database load and latency.
3. Check secondary database resources and maintenance status.
4. Verify replication lag threshold settings.
5. Check replication queue length on the primary database.

## Distinguishing evidence
Compare primary commit position with replica replay position and replication_lag. Check stale reads on replicas.

## Fix
- Check and resolve network issues.
- Increase resources on the primary database.
- Run a maintenance window on the secondary database.
- Adjust the replication lag threshold.

## Rollback / risk
- Incorrectly resolving network issues can cause further delays.
- Overloading the primary database can lead to further lag.
- Failing to run a maintenance window on the secondary database can cause further lag.
- Requires human approval before any action
