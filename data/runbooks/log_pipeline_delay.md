# Log Pipeline Delay

## Symptoms
- Delayed or missing log entries in the pipeline.
- Log entries are late or missing from the dashboard.
- Users report missing or incomplete logs in their applications.
- Pipeline processing time is longer than expected.

## Likely causes
- The log pipeline is overloaded with data.
- A recent deploy or code change introduced a new log source.
- The log processing pipeline is experiencing technical difficulties.
- The log pipeline is not properly scaled for the current workload.

## Diagnosis steps
1. Check the current log pipeline processing time and capacity.
2. Review the log pipeline configuration and ensure it's properly set up.
3. Inspect the log pipeline's performance metrics over the past 24 hours.
4. Check for any recent changes to the log pipeline or its dependencies.
5. Review the log pipeline's queue size and latency levels.

## Distinguishing evidence
Compare event timestamps with ingestion time and inspect collector buffers and dropped batches.

## Fix
- Increase the log pipeline's processing capacity by adding more workers.
- Optimize the log pipeline's configuration for better performance.
- Improve the log pipeline's data handling and processing efficiency.
- Adjust the log pipeline's scaling to match the current workload.

## Rollback / risk
- Decreasing the log pipeline's capacity could lead to further delays.
- Rolling back changes to the log pipeline configuration could reintroduce issues.
- Scaling down the log pipeline could lead to lost log data.
- Requires human approval before any changes to the log pipeline.
