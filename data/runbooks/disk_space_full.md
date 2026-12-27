# Disk Space Full

## Symptoms
- Errors such as "No space left on device" or failed writes.
- Services crash or fail health checks.
- Log files stop updating or databases refuse new writes.

## Likely causes
- Log files growing without rotation.
- Old temporary files or build artifacts that were never cleaned up.
- A database or message queue growing faster than expected.
- Core dumps from repeated crashes.

## Diagnosis steps
1. Check disk usage per mount (`df -h`).
2. Find the largest directories (`du -sh /var/* | sort -h`).
3. Check whether log rotation is configured and running.
4. Check how fast usage has grown over the last 24 hours.

## Distinguishing evidence
Check ENOSPC, no space left on device, filesystem free bytes and available inodes.

## Fix
- Compress or delete old logs that are past the retention period.
- Remove stale temporary files and old artifacts.
- Fix or enable log rotation.
- Expand the volume if growth is legitimate.

## Rollback / risk
- Deleted files cannot be recovered. Confirm the retention policy before deleting.
- Never delete database data files by hand.
- Requires human approval before any deletion.