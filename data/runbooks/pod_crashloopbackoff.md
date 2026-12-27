# Kubernetes Pod CrashLoopBackOff

## Symptoms
- Pod is repeatedly restarted due to CrashLoopBackOff.
- Error message "Failed to pull image content" or "ImagePullBackOff".
- CPU and memory usage spikes, followed by pod termination.
- Services become unavailable due to pod crashes.

## Likely causes
- ImagePullBackOff: image pull timed out or failed.
- Deletion of a required service or deployment.
- Insufficient resources (CPU, memory, network) on the node.
- Network issues with the pod's container.

## Diagnosis steps
1. Check the pod's container logs for image pull errors.
2. Verify the service or deployment exists and is running.
3. Inspect the node's resources (CPU, memory, network) to ensure they meet the pod's requirements.
4. Check the Kubernetes network for connectivity issues.

## Distinguishing evidence
Check restart count, CrashLoopBackOff and previous container logs for repeated startup failures.

## Fix
- Update the image to a newer version with a working pull policy.
- Check the service or deployment configuration for any deletion or update issues.
- Scale the pod to increase resources (CPU, memory, network) on the node.
- Restart the pod with a different container configuration.

## Rollback / risk
- Restarting the pod may lose in-flight requests. Always check the pod's logs before restarting.
- Scaling increases cost and resource requirements. Always check the node's resources before scaling.
- Requires human approval before any ...
