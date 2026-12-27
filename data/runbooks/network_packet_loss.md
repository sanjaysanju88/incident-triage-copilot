# Network Packet Loss

## Symptoms
- Increased packet loss rates (e.g., 1% to 10%).
- Services report dropped or lost connections.
- Network monitoring tools detect excessive packet retransmissions.
- End users report intermittent network issues.

## Likely causes
- Network congestion or saturation.
- Misconfigured network interfaces or routing.
- High latency or jitter in upstream connections.
- Interference from nearby networks or physical issues.

## Diagnosis steps
1. Check network interface counters for packet loss and retransmissions.
2. Monitor packet loss rates per service or application.
3. Inspect network logs for errors or warnings.
4. Run a network latency test to detect high latency or jitter.
5. Check the network topology and routing tables for anomalies.

## Distinguishing evidence
Correlate packet loss with TCP retransmissions across the affected network path.

## Fix
- Adjust network configuration to reduce congestion (e.g., increase buffer sizes).
- Verify and correct misconfigured network interfaces or routing.
- Check upstream connections for high latency or jitter and consider upgrading.
- Run a network optimization tool to identify and fix issues.

## Rollback / risk
- Incorrect adjustments can lead to further network congestion.
- Misconfigured network interfaces can cause more problems.
- Requires human approval before any ...
