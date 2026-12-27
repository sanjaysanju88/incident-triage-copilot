# Message Queue Backlog

## Symptoms
- Message queue is full, with a significant number of messages waiting to be processed.
- Message processing is delayed or skipped.
- Error rates increase on services that rely on the message queue.
- Service health checks fail due to message queue issues.

## Likely causes
- A sudden increase in message volume from a new service or feature.
- A bug in the message processing code that causes it to hang or loop.
- The message queue is not properly configured or scaled for the workload.
- A network issue or connectivity problem that prevents messages from being sent.

## Diagnosis steps
1. Check the message queue length and average message processing time.
2. Inspect the message queue for any errors or anomalies.
3. Check the service logs for any errors or warnings related to message processing.
4. Verify that the message queue is properly configured and scaled for the workload.
5. Check the network connectivity and message queue endpoints for any issues.

## Distinguishing evidence
Compare queue depth, oldest message age and consumer lag against the producer rate.

## Fix
- Increase the message queue size to accommodate the increased volume.
- Review and fix any code issues that may be causing message processing delays.
- Adjust the message queue configuration to better match the workload.
- Restart the service that is causing the issue to ensure it is properly configured.

## Rollback / risk
- Restarting the service may cause message loss or corruption.
- Increasing the message queue size may lead to performance issues if not properly configured.
- Requires human approval before any ...
