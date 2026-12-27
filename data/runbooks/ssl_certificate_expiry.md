# SSL Certificate Expiry

## Symptoms
- Automated renewal fails due to certificate expiration.
- HTTPS connections are terminated by the browser or client.
- Certificate validation errors occur when checking the certificate chain.
- Certificate is found to be expired in the certificate store.

## Likely causes
- Certificate expiration date is set too far in the future.
- Certificate renewal failed due to issues with the certificate authority (CA).
- Certificate is not properly configured for renewal.
- Renewal attempt is blocked by a firewall or security group.

## Diagnosis steps
1. Check the certificate expiration date and renewal schedule.
2. Verify the certificate renewal attempt was successful.
3. Check the certificate store for any errors or warnings.
4. Review the certificate configuration and renewal settings.

## Distinguishing evidence
Check TLS handshake errors and the certificate validity dates on the endpoint serving traffic.

## Fix
- Update the certificate expiration date to a reasonable future date.
- Retry the certificate renewal attempt using a different CA or method.
- Check the certificate configuration and renewal settings for errors.
- Use a tool to verify the certificate chain and ensure it is valid.

## Rollback / risk
- Incorrectly updating the expiration date can lead to certificate revocation.
- Incorrectly renewing the certificate can lead to a new certificate being issued with a shorter validity period.
- Requires human approval before any certificate configuration changes.
