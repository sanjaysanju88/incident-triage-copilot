# Expired API Credentials

## Symptoms
- API requests fail with "Unauthorized" or "401 Unauthorized" errors.
- Service logs show excessive authentication attempts.
- Users report issues with API integration.

## Likely causes
- API credentials have expired or been compromised.
- Password reset or token rotation was not performed.
- A new user or service was added with an invalid or missing credential.
- The credential store or cache was updated incorrectly.

## Diagnosis steps
1. Check the API credential store for expired or invalid entries.
2. Verify the last password reset or token rotation date.
3. Inspect the service logs for authentication attempt patterns.
4. Check the user or service configuration for new credentials.
5. Review the credential rotation schedule.

## Distinguishing evidence
Check for expired token, invalid_client or authentication failures immediately after credential expiration.

## Fix
- Update the API credentials in the credential store.
- Reset or rotate the affected passwords or tokens.
- Verify the new credentials are correct and valid.
- Notify affected users or services of the change.

## Rollback / risk
- Incorrectly updating credentials can cause further issues.
- Incorrectly resetting a password can lock a user out.
- Requires human approval before any password reset or credential update action
