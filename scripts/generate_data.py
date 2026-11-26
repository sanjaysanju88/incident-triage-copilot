import json
import os
import re
import sys
from pathlib import Path

from dotenv import load_dotenv
from langchain_ollama import ChatOllama
from pydantic import BaseModel, Field

ROOT = Path(__file__).resolve().parent.parent
RUNBOOK_DIR = ROOT / "data" / "runbooks"
INCIDENT_DIR = ROOT / "data" / "incidents"
INCIDENT_DIR.mkdir(parents=True, exist_ok=True)

load_dotenv(ROOT / ".env")
MODEL = os.getenv("OLLAMA_MODEL", "llama3.2")

REQUIRED_HEADINGS = ["## Symptoms", "## Likely causes", "## Diagnosis steps",
                     "## Fix", "## Rollback / risk"]

# (file name, title) for the runbooks to generate
TOPICS = [
    ("memory_leak", "Memory Leak in Service"),
    ("ssl_certificate_expiry", "SSL Certificate Expiry"),
    ("failed_deployment", "Failed Deployment"),
    ("message_queue_backlog", "Message Queue Backlog"),
    ("high_cpu_usage", "High CPU Usage"),
    ("redis_cache_cold_start", "Redis Cache Cold Start"),
    ("dns_resolution_failure", "DNS Resolution Failure"),
    ("rate_limit_429_spike", "Rate Limiting 429 Spike"),
    ("database_replication_lag", "Database Replication Lag"),
    ("slow_database_queries", "Slow Database Queries"),
    ("pod_crashloopbackoff", "Kubernetes Pod CrashLoopBackOff"),
    ("oom_killed_container", "Container OOMKilled"),
    ("third_party_api_outage", "Third-Party API Outage"),
    ("load_balancer_unhealthy_targets", "Load Balancer Unhealthy Targets"),
    ("expired_api_credentials", "Expired API Credentials"),
    ("log_pipeline_delay", "Log Pipeline Delay"),
    ("network_packet_loss", "Network Packet Loss"),
    ("config_change_regression", "Config Change Regression"),
    ("autoscaling_not_triggering", "Autoscaling Not Triggering"),
    ("database_deadlocks", "Database Deadlocks"),
    ("file_descriptor_exhaustion", "File Descriptor Exhaustion"),
    ("disk_io_saturation", "Disk I/O Saturation"),
]

SERVICES = ["checkout-api", "payments-service", "auth-service", "search-service",
            "orders-worker", "notification-service", "inventory-api", "user-profile-api"]


def get_llm(temperature=0.5):
    kwargs = {"reasoning": False} if "qwen3" in MODEL else {}
    return ChatOllama(model=MODEL, temperature=temperature,
                      num_ctx=4096, **kwargs)

def clean(text: str) -> str:
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL)
    text = text.strip()
    text = re.sub(r"^```(?:markdown)?\s*", "", text)
    text = re.sub(r"\s*```$", "", text)
    return text.strip()


def generate_runbooks():
    examples = ["db_connection_pool_exhausted", "high_api_latency", "disk_space_full"]
    style = "\n\n=====\n\n".join(
        (RUNBOOK_DIR / f"{name}.md").read_text(encoding="utf-8") for name in examples
    )
    llm = get_llm(0.5)

    for slug, title in TOPICS:
        path = RUNBOOK_DIR / f"{slug}.md"
        if path.exists() and path.stat().st_size > 0:
            print(f"skip   {slug} (already exists)")
            continue

        prompt = f"""You write incident runbooks for a software company's on-call team.
Here are three example runbooks. Copy their exact structure and headings:

{style}

=====

Write a new runbook titled "{title}".
Rules:
- Start with the line: # {title}
- Use exactly these sections: Symptoms, Likely causes, Diagnosis steps, Fix, Rollback / risk
- 3 to 5 concrete bullets or steps per section, realistic and specific
- Last bullet of Rollback / risk: "Requires human approval before any ..." action
- Output only the markdown, nothing else."""

        for attempt in range(1, 4):           
            print(f"       generating {slug}, attempt {attempt}...", flush=True)
            chunks = []
            for chunk in llm.stream(prompt):
                chunks.append(chunk.content)
                print(".", end="", flush=True)
            print()
            text = clean("".join(chunks))
            if all(h in text for h in REQUIRED_HEADINGS):
                path.write_text(text + "\n", encoding="utf-8")
                print(f"wrote  {slug}")
                break
            print(f"retry  {slug} (attempt {attempt}: missing headings)")
        else:
            print(f"FAILED {slug}")


class Incident(BaseModel):
    title: str = Field(description="Short incident title")
    alert_text: str = Field(description="1-2 sentence alert or ticket as the on-call engineer first sees it. Describe symptoms only, never name the root cause.")
    service: str
    severity: str = Field(description="One of P1, P2, P3")
    log_lines: list[str] = Field(description="3 to 5 realistic log lines or metric readings")
    root_cause: str
    resolution: str
    duration_minutes: int


def generate_incidents(count=30):
    runbooks = sorted(RUNBOOK_DIR.glob("*.md"))
    llm = get_llm(0.8).with_structured_output(Incident)

    for i in range(count):
        path = INCIDENT_DIR / f"incident_{i + 1:03}.json"
        if path.exists() and path.stat().st_size > 0:
            print(f"skip   {path.name}")
            continue

        runbook = runbooks[i % len(runbooks)]
        service = SERVICES[i % len(SERVICES)]
        prompt = f"""Invent one realistic past production incident for the service "{service}".
It must be a real-world case of this runbook:

{runbook.read_text(encoding="utf-8")}

Rules:
- The alert_text must describe only what the on-call engineer sees. Do not copy the runbook title or name the root cause.
- Make the details specific: numbers, timestamps, hostnames.
- The resolution should follow the runbook's Fix section."""

        for attempt in range(1, 4):
            try:
                inc = llm.invoke(prompt)
                data = inc.model_dump()
                data["id"] = f"INC-{i + 1:03}"
                data["expected_runbook"] = runbook.stem
                path.write_text(json.dumps(data, indent=2), encoding="utf-8")
                print(f"wrote  {path.name} -> {runbook.stem}")
                break
            except Exception as e:
                print(f"retry  {path.name} (attempt {attempt}): {type(e).__name__}")
        else:
            print(f"FAILED {path.name}")


if __name__ == "__main__":
    what = sys.argv[1] if len(sys.argv) > 1 else "all"
    if what in ("runbooks", "all"):
        generate_runbooks()
    if what in ("incidents", "all"):
        generate_incidents()