# Memory Leak in Service

## Symptoms
- Increasing Resident Memory usage over time.
- Increasing Private Bytes usage over time.
- CPU usage remains low, but memory usage increases steadily.
- Slow performance due to high memory pressure.

## Likely causes
- A memory-intensive algorithm in the service code.
- A bug in the service's garbage collection (GC) mechanism.
- A library or dependency that holds onto memory unnecessarily.
- A memory leak in a third-party library or dependency.

## Diagnosis steps
1. Check the service's memory usage over time using `top`, `htop`, or `ps -elf`.
2. Run a memory profiling tool like `mprof` or `valgrind` to identify memory leaks.
3. Inspect the service's code for any memory-intensive algorithms or functions.
4. Check the service's dependency graph for any libraries or dependencies that hold onto memory unnecessarily.

## Distinguishing evidence
Check whether heap usage grows after successive full GC cycles under stable load.

## Fix
- Review and optimize memory-intensive algorithms in the service code.
- Implement a custom garbage collection mechanism to reduce memory leaks.
- Update the service to use a more efficient library or dependency.
- Run a memory profiling tool to identify and fix memory leaks.

## Rollback / risk
- Memory leaks can cause the service to crash or become unresponsive.
- Memory leaks can lead to increased latency and decreased performance.
- Restarting the service may cause data loss or corruption.
- Requires human approval before any action to fix the memory leak.
