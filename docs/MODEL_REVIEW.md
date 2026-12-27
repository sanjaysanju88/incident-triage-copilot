# Model comparison on synthetic incidents

Both runs used the same 30-case development corpus and the new 25 runbooks. The workflow called the read tools in process with BM25, up to five initial candidates, no query rewrite and no past incidents. Local chat used CPU inference and a 300-token generation limit. The cloud run used Gemini with a 300-token output limit. These are model selection results for a specific configuration, separate from the hybrid retrieval benchmark. A correct answer requires an exact match to the synthetic label. Manual referrals count as misses.

| Model | Completed | Correct | Referred | High confidence errors | Median seconds |
|---|---:|---:|---:|---:|---:|
| Gemini 3.5 Flash Lite | 30/30 | 10 | 1 | 14 | 4.3 |
| Llama 3.2 | 30/30 | 5 | 5 | 1 | 47.3 |

## Error breakdown

The first column counts misses where the expected runbook was absent from the final list. The second counts misses where it was available. Both include abstentions.

| Model | Missing candidate | Missed despite availability | High confidence calls |
|---|---:|---:|---:|
| gemini | 13 | 7 | 24 |
| ollama | 13 | 12 | 1 |

## Case review

NONE indicates manual triage.

| Incident | Expected | Gemini | Llama |
|---|---|---|---|
| INC-001 | autoscaling_not_triggering | high_api_latency | high_api_latency |
| INC-002 | config_change_regression | db_connection_pool_exhausted | rate_limit_429_spike |
| INC-003 | database_deadlocks | slow_database_queries | high_api_latency |
| INC-004 | database_replication_lag | db_connection_pool_exhausted | NONE |
| INC-005 | db_connection_pool_exhausted | db_connection_pool_exhausted | db_connection_pool_exhausted |
| INC-006 | disk_io_saturation | disk_space_full | slow_database_queries |
| INC-007 | disk_space_full | db_connection_pool_exhausted | slow_database_queries |
| INC-008 | dns_resolution_failure | dns_resolution_failure | NONE |
| INC-009 | expired_api_credentials | expired_api_credentials | high_api_latency |
| INC-010 | failed_deployment | db_connection_pool_exhausted | db_connection_pool_exhausted |
| INC-011 | file_descriptor_exhaustion | file_descriptor_exhaustion | file_descriptor_exhaustion |
| INC-012 | high_api_latency | high_api_latency | high_api_latency |
| INC-013 | high_cpu_usage | memory_leak | memory_leak |
| INC-014 | load_balancer_unhealthy_targets | high_api_latency | high_api_latency |
| INC-015 | log_pipeline_delay | NONE | memory_leak |
| INC-016 | memory_leak | oom_killed_container | oom_killed_container |
| INC-017 | message_queue_backlog | memory_leak | high_cpu_usage |
| INC-018 | network_packet_loss | memory_leak | memory_leak |
| INC-019 | oom_killed_container | high_api_latency | high_api_latency |
| INC-020 | pod_crashloopbackoff | high_api_latency | NONE |
| INC-021 | rate_limit_429_spike | db_connection_pool_exhausted | NONE |
| INC-022 | redis_cache_cold_start | redis_cache_cold_start | redis_cache_cold_start |
| INC-023 | slow_database_queries | slow_database_queries | high_api_latency |
| INC-024 | ssl_certificate_expiry | ssl_certificate_expiry | expired_api_credentials |
| INC-025 | third_party_api_outage | third_party_api_outage | high_api_latency |
| INC-026 | autoscaling_not_triggering | memory_leak | autoscaling_not_triggering |
| INC-027 | config_change_regression | failed_deployment | db_connection_pool_exhausted |
| INC-028 | database_deadlocks | high_api_latency | high_api_latency |
| INC-029 | database_replication_lag | db_connection_pool_exhausted | high_api_latency |
| INC-030 | db_connection_pool_exhausted | db_connection_pool_exhausted | NONE |

Review wrong high confidence choices before considering any automation. Exact log quotes and matching terminology do not establish causality. Several incident labels depend on context missing from the supplied logs. These results cannot establish real-world accuracy.
