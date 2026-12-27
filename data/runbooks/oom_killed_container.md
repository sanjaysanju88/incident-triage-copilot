# Container OOMKilled

## Symptoms
- Container is terminated due to Out Of Memory (OOM) errors.
- Container crashes or fails to start.
- System logs show errors related to memory allocation.
- Processes or services are unable to run or function properly.

## Likely causes
- Insufficient memory allocated to the container.
- Memory-intensive processes or services running without proper limits.
- Incorrectly configured resource limits or constraints.
- Leaking memory or memory fragmentation in applications.

## Diagnosis steps
1. Check container resource usage and memory allocation.
2. Inspect system logs for errors related to memory allocation.
3. Identify memory-intensive processes or services.
4. Verify that resource limits are correctly configured.
5. Check for memory leaks or fragmentation in applications.

## Distinguishing evidence
Look for OOMKilled, exit 137 and memory limit events together. Exit code alone is ambiguous.

## Fix
1. Increase memory allocation for the container.
2. Limit the number of memory-intensive processes or services.
3. Adjust resource constraints or limits.
4. Investigate and fix memory leaks or fragmentation.
5. Restart the container with updated configuration.

## Rollback / risk
- Incorrect changes can cause further resource issues.
- Restarting may drop in-flight requests or sessions.
- Requires human approval before any memory allocation or process adjustments.
