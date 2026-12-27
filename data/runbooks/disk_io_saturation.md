# Disk I/O Saturation

## Symptoms
- High disk usage (p99) above 90%
- System crashes or fails health checks
- Services slow down or become unresponsive
- Error rate climbs on disk-intensive operations

## Likely causes
- A sudden increase in disk-intensive operations (e.g., database writes)
- A large log file or temporary file that's not being rotated
- A poorly configured disk I/O scheduler
- A resource-intensive process running in the background

## Diagnosis steps
1. Check disk usage per mount (`df -h`)
2. Find the largest directories (`du -sh /var/* | sort -h`)
3. Check disk I/O scheduler configuration and adjust if necessary
4. Monitor disk I/O stats for the last 24 hours

## Distinguishing evidence
Correlate elevated disk await, queue depth and iowait with normal free space.

## Fix
- Increase the disk I/O buffer size
- Adjust the disk I/O scheduler to prioritize read-heavy operations
- Increase the disk space or add a new disk for the resource-intensive process
- Implement a disk rotation schedule to manage log file growth

## Rollback / risk
- Rolling back changes can cause data loss or corruption
- Requires human approval before any disk space changes or adjustments
