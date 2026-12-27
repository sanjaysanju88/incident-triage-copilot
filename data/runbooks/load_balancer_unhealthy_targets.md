# Load Balancer Unhealthy Targets

## Symptoms
- The load balancer reports an unhealthy target.
- The target is listed as "down" or "unhealthy" in the load balancer configuration.
- The service is not returning any responses or is returning an error.
- The health check fails and the service is not considered healthy.

## Likely causes
- A service instance is down or unreachable.
- A service instance is experiencing high latency or errors.
- A service instance is under heavy load or resource-constrained.
- The health check configuration is incorrect or outdated.

## Diagnosis steps
1. Check the load balancer logs for errors or warnings.
2. Verify the service instance is running and responding.
3. Check the service instance's CPU, memory, and network usage.
4. Verify the health check configuration and ensure it matches the service's status.
5. Check the load balancer's configuration for any issues or updates.

## Distinguishing evidence
Compare target health and failed load balancer health checks with direct backend responses.

## Fix
- Restart the unhealthy service instance.
- Check the service instance's logs for errors and resolve them.
- Scale the service instance to reduce load or increase resources.
- Update the health check configuration to match the service's status.
- Verify the load balancer's configuration and ensure it is correct.

## Rollback / risk
- Restarting may cause downtime or lost requests. 
- Scaling or updating configurations can introduce new issues. 
- Requires human approval before any action.
