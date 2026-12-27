# DNS Resolution Failure

## Symptoms
- Services cannot resolve hostnames or domain names.
- API requests fail with "no host available" or "no address associated".
- Email sending and receiving fails with "unknown host" errors.
- Network connectivity is affected, causing multiple service failures.

## Likely causes
- A recent DNS server configuration change.
- A DNS server outage or maintenance.
- Incorrect DNS server IP addresses.
- A network segment or firewall issue blocking DNS resolution.

## Diagnosis steps
1. Check the DNS server IP addresses used by the service.
2. Verify that the DNS server is online and responding.
3. Check the DNS server's cache and query logs for errors.
4. Compare the current DNS configuration with the previous version.
5. Check the network segment or firewall configuration for DNS resolution.

## Distinguishing evidence
Look for NXDOMAIN, SERVFAIL or resolver timeout while a direct IP probe succeeds.

## Fix
- Update the DNS server IP addresses to the latest version.
- Restart the DNS server to apply changes.
- Check the DNS server's cache and query logs for errors.
- Verify that the DNS server is responding correctly.
- Open a ticket to review the DNS server configuration.

## Rollback / risk
- Changes to the DNS server configuration can cause temporary network outages.
- Incorrect DNS server IP addresses can lead to incorrect service resolution.
- Requires human approval before any DNS server changes or restarts.
