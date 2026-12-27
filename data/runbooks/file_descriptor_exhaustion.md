# File Descriptor Exhaustion

## Symptoms
- High error rate on `getaddrinfo` or `connect` calls.
- High CPU usage on the service hosts.
- Slow or failed DNS lookups.

## Likely causes
- A sudden increase in concurrent connections.
- An inefficient socket reuse strategy.
- A bug in the application that holds file descriptors.
- A configuration that limits the number of file descriptors.

## Diagnosis steps
1. Check the number of open file descriptors per process using `lsof -p <pid>`.
2. Look for processes with high file descriptor usage using `top -u <username>`.
3. Check the socket reuse strategy using `netstat -an`.
4. Inspect the application's code for potential file descriptor leaks.

## Distinguishing evidence
Check EMFILE, too many open files and open file descriptors against the process limit.

## Fix
- Increase the maximum number of file descriptors allowed per process.
- Implement a socket reuse strategy to reduce the number of new sockets created.
- Fix any file descriptor leaks in the application code.
- Monitor the number of file descriptors and adjust as necessary.

## Rollback / risk
- Requires human approval before any actions that may temporarily increase file descriptor usage.
- Requires careful monitoring to avoid overwhelming the system with too many file descriptors.
- Requires a thorough investigation to identify the root cause of the issue.
- Requires a coordinated effort to implement the fix and ensure the system is stable.
