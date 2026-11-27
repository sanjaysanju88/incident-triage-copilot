"""Generate synthetic runbooks and incidents for the incident-copilot project.

Usage (from the project root, venv active):
    python scripts\\generate_data.py runbooks
    python scripts\\generate_data.py incidents
    python scripts\\generate_data.py all

Models (override with environment variables if you like):
    RUNBOOK_MODEL  default llama3.2
    INCIDENT_MODEL default qwen3:4b
"""
import json
import os
import random
import re
import sys
from datetime import datetime, timedelta
from pathlib import Path

from dotenv import load_dotenv
from langchain_ollama import ChatOllama
from pydantic import BaseModel, Field

ROOT = Path(__file__).resolve().parent.parent
RUNBOOK_DIR = ROOT / "data" / "runbooks"
INCIDENT_DIR = ROOT / "data" / "incidents"
RUNBOOK_DIR.mkdir(parents=True, exist_ok=True)
INCIDENT_DIR.mkdir(parents=True, exist_ok=True)

load_dotenv(ROOT / ".env")
RUNBOOK_MODEL = os.getenv("RUNBOOK_MODEL", "llama3.2")
INCIDENT_MODEL = os.getenv("INCIDENT_MODEL", "qwen3:4b")

REQUIRED_HEADINGS = ["## Symptoms", "## Likely causes", "## Diagnosis steps",
                     "## Fix", "## Rollback / risk"]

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

# words too generic to count as a "leak" of the runbook topic
GENERIC_WORDS = {"failed", "usage", "space", "third", "party", "change", "targets", "service", "memory"}


def get_llm(model: str, temperature: float):
    kwargs = {"reasoning": False} if "qwen3" in model else {}
    return ChatOllama(model=model, temperature=temperature, num_ctx=4096, **kwargs)


def clean(text: str) -> str:
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL).strip()
    text = re.sub(r"^```(?:markdown)?\s*", "", text)
    text = re.sub(r"\s*```$", "", text)
    return text.strip()


# ----------------------------------------------------------------- runbooks
def generate_runbooks():
    examples = ["db_connection_pool_exhausted", "high_api_latency", "disk_space_full"]
    style = "\n\n=====\n\n".join(
        (RUNBOOK_DIR / f"{name}.md").read_text(encoding="utf-8") for name in examples
    )
    llm = get_llm(RUNBOOK_MODEL, 0.5)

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
            if all(h in text for h in REQUIRED_HEADINGS) and text.count("\n## ") == 5:
                path.write_text(text + "\n", encoding="utf-8")
                print(f"wrote  {slug}")
                break
            print(f"retry  {slug} (attempt {attempt}: missing headings)")
        else:
            print(f"FAILED {slug}")


# ---------------------------------------------------------------- incidents
class IncidentDraft(BaseModel):
    """Only the free-text parts. Python adds metrics, times, severity and ids."""
    title: str = Field(description="Short title describing only the visible symptom, max 8 words")
    symptom: str = Field(description="One sentence, max 20 words: what users or engineers observe. No numbers.")
    cause_log_lines: list[str] = Field(
        min_length=2, max_length=3,
        description="2 or 3 application log lines (no timestamps) that hint at the real cause")
    root_cause: str = Field(description="One specific sentence naming the exact setting, value, query or component that failed")
    resolution: str = Field(description="2 or 3 sentences with concrete actions from the runbook Fix section")


def topic_keywords(stem: str) -> list[str]:
    words = [w for w in stem.split("_") if len(w) >= 5 and w not in GENERIC_WORDS]
    return [w[:6] for w in words]


def leaks_answer(title: str, symptom: str, stem: str) -> bool:
    visible = f"{title} {symptom}".lower()
    if stem.replace("_", " ") in visible:
        return True
    extra = {"memory_leak": ["leak"]}.get(stem, [])
    return any(k in visible for k in topic_keywords(stem) + extra)


def strip_timestamp(line: str) -> str:
    return re.sub(r"^\s*\[?\d{4}-\d{2}-\d{2}[T ][\d:.]+Z?\]?:?\s*", "", line).strip()


def generate_incidents(count=30):
    runbooks = sorted(RUNBOOK_DIR.glob("*.md"))
    llm = get_llm(INCIDENT_MODEL, 0.8).with_structured_output(IncidentDraft)

    for i in range(count):
        path = INCIDENT_DIR / f"incident_{i + 1:03}.json"
        if path.exists() and path.stat().st_size > 0:
            print(f"skip   {path.name}")
            continue

        runbook = runbooks[i % len(runbooks)]
        service = SERVICES[i % len(SERVICES)]

        # Python decides every exact fact, so each incident differs and stays consistent
        rng = random.Random(i)
        baseline = rng.choice([120, 200, 250, 300, 400])
        peak = baseline * rng.randint(4, 10)
        err = rng.randint(3, 25)
        t0 = datetime(2026, 11, rng.randint(1, 25), rng.randint(0, 23), rng.randint(0, 59))
        severity = "P1" if err >= 15 else "P2" if err >= 8 else "P3"
        duration = {"P1": rng.randint(60, 240), "P2": rng.randint(30, 120),
                    "P3": rng.randint(15, 60)}[severity]

        prompt = f"""Invent one realistic past production incident for the service "{service}".
Its true root cause is the problem described in this runbook:

{runbook.read_text(encoding="utf-8")}

Context (already recorded elsewhere, do not repeat these numbers):
p95 latency rose to {peak} ms from a baseline of {baseline} ms, error rate {err}%.

Rules:
- title and symptom describe only what users see (slow pages, failed requests, stuck jobs).
  Never use the runbook title or its key words, and never mention the cause.
- cause_log_lines: 2 or 3 realistic application log lines WITHOUT timestamps,
  with hostnames and numbers that hint at the cause (for example connection counts or memory percent).
- root_cause must match the cause_log_lines and the runbook.
- resolution must follow the runbook's Fix section."""

        for attempt in range(1, 6):
            try:
                d = llm.invoke(prompt)
                if leaks_answer(d.title, d.symptom, runbook.stem):
                    raise ValueError("title or symptom leaks the runbook topic")

                logs = [f"{t0:%Y-%m-%dT%H:%MZ} ALERT {service} p95_latency_ms={peak} "
                        f"baseline_ms={baseline} error_rate_pct={err}"]
                for k, line in enumerate(d.cause_log_lines, start=1):
                    ts = t0 + timedelta(minutes=k)
                    logs.append(f"{ts:%Y-%m-%dT%H:%MZ} {strip_timestamp(line)}")

                data = {
                    "id": f"INC-{i + 1:03}",
                    "title": d.title.strip(),
                    "alert_text": (f"{service} p95 latency {peak} ms (baseline {baseline} ms) "
                                   f"since {t0:%Y-%m-%dT%H:%MZ}, error rate {err}%. "
                                   f"{d.symptom.strip()}"),
                    "service": service,
                    "severity": severity,
                    "log_lines": logs,
                    "root_cause": d.root_cause.strip(),
                    "resolution": d.resolution.strip(),
                    "duration_minutes": duration,
                    "expected_runbook": runbook.stem,
                }
                path.write_text(json.dumps(data, indent=2), encoding="utf-8")
                print(f"wrote  {path.name} -> {runbook.stem}")
                break
            except Exception as e:
                print(f"retry  {path.name} (attempt {attempt}): {type(e).__name__}: {e}")
        else:
            print(f"FAILED {path.name}")


if __name__ == "__main__":
    what = sys.argv[1] if len(sys.argv) > 1 else "all"
    if what in ("runbooks", "all"):
        generate_runbooks()
    if what in ("incidents", "all"):
        generate_incidents()