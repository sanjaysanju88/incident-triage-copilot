# Rate Limiting 429 Spike

## Symptoms
- 429 Too Many Requests error on API endpoints.
- API latency increases sharply.
- Error rate climbs on endpoints that are rate limited.
- Slow or non-responsive API behavior.

## Likely causes
- Unexpected traffic spike from a large user base.
- Poorly configured rate limiting.
- A security vulnerability allowing brute-force attacks.
- A recent deploy that introduced a new resource-intensive endpoint.

## Diagnosis steps
1. Check API request rate and error count per endpoint.
2. Review recent traffic patterns and user activity.
3. Inspect rate limiting configuration and rules.
4. Check for security vulnerabilities in code or dependencies.

## Distinguishing evidence
Confirm HTTP 429, Retry-After and request quota counters for the affected client.

## Fix
1. Increase rate limiting quotas for affected endpoints.
2. Implement a temporary rate limiting cap to prevent abuse.
3. Review and adjust security settings to prevent brute-force attacks.
4. Investigate and fix the root cause of the traffic spike.

## Rollback / risk
- Rate limiting changes may temporarily impact legitimate users.
- Improperly configured rate limiting can lead to abuse.
- Requires human approval before any rate limiting adjustments.
- Requires human review and approval before releasing changes.
