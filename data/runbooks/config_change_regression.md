# Config Change Regression

## Symptoms
- API error rate increases by 20% or more.
- Request latency (p95) rises above 500 ms.
- Endpoints report errors in authentication or authorization.
- Users report unexpected behavior or crashes.

## Likely causes
- Incompatible changes to database schema.
- Incorrectly implemented or missing caching mechanisms.
- Changes to service dependencies or libraries.
- Incorrectly configured logging or monitoring.
- Changes to resource allocation or quotas.

## Diagnosis steps
1. Check API error rate and latency per endpoint for the last 24 hours.
2. Verify database schema changes were correctly applied.
3. Inspect service logs for errors or warnings.
4. Check caching mechanisms are correctly implemented.
5. Review changes to dependencies or libraries.

## Distinguishing evidence
Check whether failures started at a configuration revision and affect only instances using the changed setting.

## Fix
- Roll back database schema changes to a known good version.
- Disable caching mechanisms until issues are resolved.
- Update dependencies or libraries to a known good version.
- Reconfigure logging or monitoring to a default setting.
- Rebalance resource allocation or quotas.

## Rollback / risk
- Rollbacks can reintroduce old bugs. Confirm the previous version is safe.
- Changes to caching mechanisms can cause performance issues. Always test.
- Changes to dependencies or libraries can introduce new issues. Always test.
- Requires human approval before any rollback or configuration change.
