We are creating a new runbook titled "Memory Leak in Service"
 We must follow the exact structure and headings as in the examples:
   # Memory Leak in Service

   ## Symptoms
   - ... (3-5 concrete bullets)

   ## Likely causes
   - ... (3-5 concrete bullets)

   ## Diagnosis steps
   - ... (3-5 concrete bullets)

   ## Fix
   - ... (3-5 concrete bullets)

   ## Rollback / risk
   - ... (3-5 concrete bullets, with the last one being: "Requires human approval before any ...")

 Rules for the output:
   - Start with the line: # Memory Leak in Service
   - Use exactly the sections: Symptoms, Likely causes, Diagnosis steps, Fix, Rollback / risk
   - 3 to 5 concrete bullets per section, realistic and specific
   - Last bullet of Rollback / risk: "Requires human approval before any ..." (so we have to end with that phrase)

 We'll make sure the bullets are realistic for a memory leak in a service.

 Let's think step by step:

 Symptoms (3-5):
   - Service becomes slow and unresponsive over time.
   - Memory usage (p99) steadily increases without a clear reason.
   - The service crashes or restarts periodically (OOM kills).
   - Error rates for the service (like 5xx errors) rise as memory pressure increases.
   - The service may show high CPU usage but the memory leak is the primary issue.

 Likely causes (3-5):
   - Unreleased resources in the code (e.g., open file handles, network connections).
   - Memory-intensive operations that are not properly bounded (e.g., infinite loops, large data processing).
   - Third-party libraries with known memory leaks.
   - Recent code changes that introduced a memory leak (e.g., a new feature without proper cleanup).
   - Improper use of object pooling or caching mechanisms.

 Diagnosis steps (3-5):
   1. Check the memory usage over time (e.g., using `ps -eo pmem,cmd` or similar) to see the trend.
   2. Use a memory profiler (like `py-spy` for Python) to identify the object that is holding the most memory.
   3. Check for known memory leaks in the stack traces (e.g., by analyzing the heap dumps).
   4. Compare the memory usage with the service's previous state (e.g., before the leak was reported).
   5. Look for recent code changes that might have introduced the leak (using the version control history).

 Fix (3-5):
   - Identify and fix the root cause (e.g., close resources properly, reduce the memory footprint).
   - Increase the service's memory limit temporarily to avoid OOM kills (if the leak is not fixed immediately).
   - Scale out the service to distribute the load (if the leak is not fixed, but the service is critical).
   - Implement memory monitoring and alerts to catch leaks early.
   - Roll back the service to a version without the leak (if the leak was introduced by a recent deploy).

 Rollback / risk (3-5, last one: "Requires human approval before any ..."):
   - The fix might be complex and could take time, so the service might be down during the fix.
   - Increasing memory limits can cause other resources to be exhausted (e.g., CPU, disk).
   - Rolling back a service might reintroduce the leak if the previous version had the same issue.
   - Requires human approval before any fix that involves changing the service's memory configuration.

 But note: the last bullet must be: "Requires human approval before any ... action"

 Let's write the runbook accordingly.

 We have to be specific and realistic.

 Revised plan for each section:

 Symptoms (4 bullets):
   - Service memory usage (p99) steadily increases over time without a clear pattern.
   - The service becomes slow and unresponsive as memory pressure builds.
   - The service crashes due to out-of-memory (OOM) kills, leading to restarts.
   - Error rates for the service (e.g., 5xx errors) rise as memory pressure increases.

 Likely causes (4 bullets):
   - Unreleased resources in the application code (e.g., open file descriptors, network connections).
   - Memory-intensive operations that are not properly bounded (e.g., large data processing without limits).
   - Third-party libraries with known memory leaks (e.g., a recent update of a dependency).
   - Recent code deployments that introduced a memory leak without thorough testing.

 Diagnosis steps (4 bullets):
   1. Check the memory usage trend over the last 24 hours using the service's monitoring system.
   2. Run a memory profile (e.g., with `py-spy` for Python) to identify the object with the highest memory usage.
   3. Check the service logs for OOM errors and stack traces to pinpoint the leak source.
   4. Compare the current memory usage with the previous known good state (e.g., from the last deploy).

 Fix (4 bullets):
   - Fix the root cause by releasing resources (e.g., closing connections, files) in the code.
   - Temporarily increase the memory limit for the service to avoid immediate OOM kills.
   - Scale out the service to distribute the memory load (if the leak is not fixed immediately).
   - Implement a memory monitoring alert that triggers when memory usage exceeds 90% of the allocated limit.

 Rollback / risk (4 bullets, last one: "Requires human approval before any ..."):
   - The temporary memory increase can cause other resource constraints (e.g., CPU, disk) to be exceeded.
   - Rolling back the service might reintroduce the leak if the previous version had the same issue.
   - The fix might require code changes that are not immediately available (e.g., waiting for a patch).
   - Requires human approval before any memory configuration change.

 However, note: the last bullet must be exactly: "Requires human approval before any ..." and we have to choose an action.

 Let's write the runbook with these in mind.

 We'll output only the markdown.

 Important: The examples use a specific style: 
   - The section headings are in bold with double hashes (##)
   - Each bullet starts with a dash and a space.

 Let's write:

# Memory Leak in Service

## Symptoms
- Service memory usage (p99) steadily increases over time without a clear pattern.
- The service becomes slow and unresponsive as memory pressure builds.
- The service crashes due to out-of-memory (OOM) kills, leading to restarts.
- Error rates for the service (e.g., 5xx errors) rise as memory pressure increases.

## Likely causes
- Unreleased resources in the application code (e.g., open file descriptors, network connections).
- Memory-intensive operations that are not properly bounded (e.g., large data processing without limits).
- Third-party libraries with known memory leaks (e.g., a recent update of a dependency).
- Recent code deployments that introduced a memory leak without thorough testing.

## Diagnosis steps
1. Check the memory usage trend over the last 24 hours using the service's monitoring system.
2. Run a memory profile (e.g., with `py-spy` for Python) to identify the object with the highest memory usage.
3. Check the service logs for OOM errors and stack traces to pinpoint the leak source.
4. Compare the current memory usage with the previous known good state (e.g., from the last deploy).

## Fix
- Fix the root cause by releasing resources (e.g., closing connections, files) in the code.
- Temporarily increase the memory limit for the service to avoid immediate OOM kills.
- Scale out the service to distribute the memory load (if the leak is not fixed immediately).
- Implement a memory monitoring alert that triggers when memory usage exceeds 90% of the allocated limit.

## Rollback / risk
- The temporary memory increase can cause other resource constraints (e.g., CPU, disk) to be exceeded.
- Rolling back the service might reintroduce the leak if the previous version had the same issue.
- The fix might require code changes that are not immediately available (e.g., waiting for a patch).
- Requires human approval before any memory configuration change.

 But note: the last bullet of Rollback / risk must be exactly: "Requires human approval before any ..." and we have to make sure it's the last bullet.

 In the above, the last bullet is: "Requires human approval before any memory configuration change."

 However, the examples have a specific pattern for the last bullet: it's a phrase that ends with "action". We can adjust the action to be more generic? But the problem says: "Last bullet of Rollback / risk: 'Requires human approval before any ...' action"

 We can write: "Requires human approval before any memory configuration change."

 But let's check the examples: 
   In the first runbook: "Requires human approval before any restart or query kill."
   In the second: "Requires human approval before any rollback or scaling action."

 So we can say: "Requires human approval before any memory configuration change."

 However, note: the problem says "any ..." so we have to be specific.

 Alternatively, we can say: "Requires human approval before any change to the service's memory limits."

 But to be consistent with the examples, we'll use a phrase that is clear.

 Let me adjust to be more precise.

 Revised Rollback / risk last bullet: "Requires human approval before any memory limit adjustment."

 But the problem says: "Last bullet of Rollback / risk: 'Requires human approval before any ...' action"

 So we write: "Requires human approval before any memory configuration change."

 However, the examples use the phrase "action" at the end? Actually, the examples have:

   First runbook: "restart or query kill" -> so the phrase is "before any restart or query kill"

   Second runbook: "rollback or scaling action"

 So we can do: "memory configuration change"

 But note: the problem says: "any ..." and then the action. We can choose a specific action.

 Since the runbook is for memory leak, the actions are about memory configuration.

 Let's write: "Requires human approval before any memory limit change."

 However, the problem says: "any ... action", so we can write: "Requires human approval before any memory configuration change."

 But to be safe, let's make it: "Requires human approval before any memory limit adjustment."

 But the examples are not too specific. We'll go with: "Requires human approval before any memory configuration change."

 However, the problem says: "Output only the markdown, nothing else."

 Let's write the runbook exactly as described.

 Final version:

# Memory Leak in Service

## Symptoms
- Service memory usage (p99) steadily increases over time without a clear pattern.
- The service becomes slow and unresponsive as memory pressure builds.
- The service crashes due to out-of-memory (OOM) kills, leading to restarts.
- Error rates for the service (e.g., 5xx errors) rise as memory pressure increases.

## Likely causes
- Unreleased resources in the application code (e.g., open file descriptors, network connections).
- Memory-intensive operations that are not properly bounded (e.g., large data processing without limits).
- Third-party libraries with known memory leaks (e.g., a recent update of a dependency).
- Recent code deployments that introduced a memory leak without thorough testing.

## Diagnosis steps
1. Check the memory usage trend over the last 24 hours using the service's monitoring system.
2. Run a memory profile (e.g., with `py-spy` for Python) to identify the object with the highest memory usage.
3. Check the service logs for OOM errors and stack traces to pinpoint the leak source.
4. Compare the current memory usage with the previous known good state (e.g., from the last deploy).

## Fix
- Fix the root cause by releasing resources (e.g., closing connections, files) in the code.
- Temporarily increase the memory limit for the service to avoid immediate OOM kills.
- Scale out the service to distribute the memory load (if the leak is not fixed immediately).
- Implement a memory monitoring alert that triggers when memory usage exceeds 90% of the allocated limit.

## Rollback / risk
- The temporary memory increase can cause other resource constraints (e.g., CPU, disk) to be exceeded.
- Rolling back the service might reintroduce the leak if the previous version had the same issue.
- The fix might require code changes that are not immediately available (e.g., waiting for a patch).
- Requires human approval before any memory configuration change.

 But note: the problem says "3 to 5 concrete bullets per section". We have 4 in each section.

 However, the examples have 4 in the first runbook (Diagnosis steps: 4 steps), so 4 is acceptable.

 Let's output this.

 Important: The examples use a single space after the dash and then the bullet. We'll do that.

 Also, the examples have a line of "=====" between runbooks, but the problem says: "Copy their exact structure and headings" and we are writing a new runbook. So we don't output the "=====" for this one.

 We are only outputting the runbook for "Memory Leak in Service".

 Let's write the markdown.
</think>

# Memory Leak in Service

## Symptoms
- Service memory usage (p99) steadily increases over time without a clear pattern.
- The service becomes slow and unresponsive as memory pressure builds.
- The service crashes due to out-of-memory (OOM) kills, leading to restarts.
- Error rates for the service (e.g., 5xx errors) rise as memory pressure increases.

## Likely causes
- Unreleased resources in the application code (e.g., open file descriptors, network connections).
- Memory-intensive operations that are not properly bounded (e.g., large data processing without limits).
- Third-party libraries with known memory leaks (e.g., a recent update of a dependency).
- Recent code deployments that introduced a memory leak without thorough testing.

## Diagnosis steps
1. Check the memory usage trend over the last 24 hours using the service's monitoring system.
2. Run a memory profile (e.g., with `py-spy` for Python) to identify the object with the highest memory usage.
3. Check the service logs for OOM errors and stack traces to pinpoint the leak source.
4. Compare the current memory usage with the previous known good state (e.g., from the last deploy).

## Fix
- Fix the root cause by releasing resources (e.g., closing connections, files) in the code.
- Temporarily increase the memory limit for the service to avoid immediate OOM kills.
- Scale out the service to distribute the memory load (if the leak is not fixed immediately).
- Implement a memory monitoring alert that triggers when memory usage exceeds 90% of the allocated limit.

## Rollback / risk
- The temporary memory increase can cause other resource constraints (e.g., CPU, disk) to be exceeded.
- Rolling back the service might reintroduce the leak if the previous version had the same issue.
- The fix might require code changes that are not immediately available (e.g., waiting for a patch).
- Requires human approval before any memory configuration change
