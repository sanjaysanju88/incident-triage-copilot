# Failed Deployment

## Symptoms
- Service is not available or responding.
- Logs indicate a deployment failure.
- Deployment status shows an error.
- Error messages point to a deployment issue.

## Likely causes
- Incompatible dependencies between services.
- Incorrect configuration or environment variables.
- Missing or incorrect build artifacts.
- Insufficient disk space or permissions.

## Diagnosis steps
1. Check the deployment logs for errors.
2. Verify that all services are properly connected.
3. Inspect the configuration files and environment variables.
4. Check the build artifacts and dependencies.

## Distinguishing evidence
Compare canary errors with the previous image and check rollout status and readiness failures.

## Fix
- Review the deployment script for errors.
- Check the build artifacts for missing dependencies.
- Compare the deployment logs with previous successful deployments.
- Verify that all services are running with the correct configuration.

## Rollback / risk
- Rollback the deployment to a known good version.
- Requires human approval before any rollback or redeployment action.
