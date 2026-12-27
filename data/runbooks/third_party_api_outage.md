# Third-Party API Outage

## Symptoms
- API calls return an error response with no error message.
- API latency is significantly higher than normal.
- API request timeouts or fail with a "Connection timed out" error.
- API responses contain unexpected or missing data.
- Users report issues with dependent services that rely on the API.

## Likely causes
- The API is experiencing technical difficulties due to maintenance or upgrades.
- The API is being throttled or rate-limited by the service provider.
- The API is experiencing a denial-of-service (DoS) attack.
- The API is experiencing a problem with its underlying infrastructure.
- The API is experiencing a problem with its dependencies or integrations.

## Diagnosis steps
1. Check the API's status page for any information on outages or maintenance.
2. Check the API's error logs for any clues on what might be causing the issue.
3. Verify that the API's credentials and API keys are correct.
4. Check the API's response headers for any indication of throttling or rate limiting.
5. Verify that the API's dependencies and integrations are functioning correctly.

## Distinguishing evidence
Compare upstream provider failures across independent clients with healthy internal dependencies.

## Fix
- Check the API's status page for any information on when the outage is expected to be resolved.
- Reach out to the API provider for assistance and guidance.
- Implement a temporary workaround or proxy to bypass the outage.
- Update the API's credentials and API keys to ensure they are correct.
- Investigate and resolve any issues with the API's dependencies or integrations.

## Rollback / risk
- Rolling back changes to the API configuration or credentials may reintroduce issues.
- Scaling out the API or increasing its capacity may increase costs and complexity.
- Requires human approval before any action to troubleshoot or resolve the issue.
