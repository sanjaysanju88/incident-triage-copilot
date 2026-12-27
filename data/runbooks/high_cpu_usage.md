# High CPU Usage

## Symptoms
- p95 or p99 CPU usage exceeds 80% for more than 30 minutes.
- Users report slow or unresponsive applications.
- Error rate may be normal at first, then rise as CPU usage increases.

## Likely causes
- A slow or inefficient algorithm in a service.
- A recent deploy that introduced a resource-intensive new feature.
- A high volume of concurrent requests from a sudden spike in traffic.
- A misconfigured or poorly tuned service.

## Diagnosis steps
1. Check CPU usage per process (`top -u <service_name> -n 1`).
2. Monitor CPU usage over time to identify the peak usage event.
3. Check the service's configuration and tuning settings.
4. Inspect the service's code for potential performance bottlenecks.

## Distinguishing evidence
Look for sustained CPU saturation, throttling and a growing runnable queue.

## Fix
- Optimize or refactor the slow or inefficient algorithm.
- Roll back to the last known good version if a recent deploy caused the issue.
- Increase the service's resource limits temporarily to handle the spike in traffic.
- Monitor and adjust the service's tuning settings to prevent future issues.

## Rollback / risk
- Rollbacks can reintroduce old bugs. Confirm the previous version is safe.
- Scaling out increases cost and resource utilization.
- Requires human approval before any rollback or scaling action.
