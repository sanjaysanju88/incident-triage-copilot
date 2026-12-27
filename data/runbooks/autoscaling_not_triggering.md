# Autoscaling Not Triggering

## Symptoms
- Autoscaling is not triggering to increase or decrease replicas.
- CPU usage remains high despite scaling.
- Memory usage is not decreasing after scaling down.
- API latency remains high despite scaling.

## Likely causes
- Inadequate monitoring threshold values.
- Incorrect scaling strategy or policy.
- Insufficient autoscaling configuration or missing scaling rules.
- Network or service host issues preventing autoscaling.

## Diagnosis steps
1. Check the autoscaling configuration and policy.
2. Verify that monitoring threshold values are set correctly.
3. Check the autoscaling triggers and conditions.
4. Review the scaling strategy and adjust as needed.
5. Check the service host and network for issues.

## Distinguishing evidence
Compare desired replicas against actual replicas and HPA scaling events. Look for missing metrics or a max replica limit.

## Fix
- Review and adjust the monitoring threshold values.
- Update the scaling policy to use the correct strategy.
- Add or update scaling rules to ensure proper scaling.
- Check the service host and network for issues and resolve them.

## Rollback / risk
- Scaling out can increase load on the service hosts.
- Scaling in can reduce the number of replicas, potentially affecting performance.
- Requires human approval before any autoscaling action.
