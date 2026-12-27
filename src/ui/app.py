r"""Review screen for the incident triage copilot.

Start the API first (uvicorn src.api.main:app --port 8000), then in a second terminal:
    streamlit run src/ui/app.py
"""
import hmac
import os
import re
import time

import httpx
import streamlit as st

API = os.getenv("API_URL", "http://127.0.0.1:8000")
UI_PASSWORD = os.getenv("UI_PASSWORD", "")

st.set_page_config(
    page_title="Incident Copilot",
    page_icon=":material/troubleshoot:",
    layout="wide",
)


def require_login() -> None:
    """Shared-password gate. Only active when UI_PASSWORD is set, so local use needs no login.

    Set it for any internet-facing deployment: the UI can start investigations (which spend
    LLM quota), approve tickets and reset incidents, and still need an individual API token.
    """
    if not UI_PASSWORD or st.session_state.get("authed"):
        return
    st.title("Incident Copilot", anchor=False)
    with st.form("login"):
        attempt = st.text_input("Password", type="password")
        if st.form_submit_button("Sign in", type="primary"):
            if hmac.compare_digest(attempt.encode(), UI_PASSWORD.encode()):
                st.session_state["authed"] = True
                st.rerun()
            time.sleep(1)  # slow down password guessing
            st.error("Wrong password.")
    st.stop()


require_login()
token = st.sidebar.text_input("Personal API token", type="password", key="api_token")
if not token:
    st.info("Enter your personal API token in the sidebar to load the incident queue.")
    st.stop()

SEVERITY_COLORS = {"P1": "red", "P2": "orange", "P3": "blue"}
STATUS_META = {
    "new": ("New", ":material/fiber_new:", "blue"),
    "awaiting_approval": ("Awaiting approval", ":material/pending_actions:", "orange"),
    "done": ("Done", ":material/task_alt:", "green"),
    "unknown": ("Incomplete", ":material/warning:", "red"),
}


def api(method: str, path: str, **kwargs):
    try:
        response = httpx.request(method, API + path, timeout=300, headers={"Authorization": "Bearer " + token}, **kwargs)
    except httpx.HTTPError as e:
        st.error(
            f"Cannot reach the API at {API}. Is it running? ({type(e).__name__})",
            icon=":material/cloud_off:",
        )
        st.stop()
    if response.status_code >= 400:
        detail = response.json().get("detail", response.text) if response.content else response.status_code
        st.error(f"API error {response.status_code}: {detail}", icon=":material/error:")
        st.stop()
    return response.json()


def _parse_telemetry(alert_text: str) -> tuple[int | None, int | None, int | None]:
    lat = re.search(r"p95 latency\s+(\d+)\s*ms\s*\(baseline\s+(\d+)\s*ms\)", alert_text)
    err = re.search(r"error rate\s+(\d+)%", alert_text)
    p95 = int(lat.group(1)) if lat else None
    base = int(lat.group(2)) if lat else None
    err_pct = int(err.group(1)) if err else None
    return p95, base, err_pct


def _gauge_option(score_pct: int, label: str, is_dark: bool) -> dict:
    track = "#1e293b" if is_dark else "#eceae4"
    divider = "#111827" if is_dark else "#ffffff"
    detail_color = "#f8fafc" if is_dark else "#18181b"
    title_color = "#94a3b8" if is_dark else "#71717a"
    return {
        "series": [
            {
                "type": "gauge",
                "startAngle": 200,
                "endAngle": -20,
                "min": 0,
                "max": 100,
                "splitNumber": 30,
                "radius": "95%",
                "center": ["50%", "62%"],
                "progress": {
                    "show": True,
                    "width": 16,
                    "itemStyle": {"color": "#f9571b"},
                },
                "axisLine": {
                    "lineStyle": {
                        "width": 16,
                        "color": [[1, track]],
                    }
                },
                "pointer": {"show": False},
                "axisTick": {"show": False},
                "splitLine": {
                    "show": True,
                    "length": 16,
                    "distance": -16,
                    "lineStyle": {"color": divider, "width": 3},
                },
                "axisLabel": {"show": False},
                "detail": {
                    "valueAnimation": True,
                    "fontSize": 34,
                    "fontWeight": 700,
                    "color": detail_color,
                    "offsetCenter": [0, "-5%"],
                    "formatter": "{value}%",
                },
                "title": {
                    "offsetCenter": [0, "28%"],
                    "fontSize": 13,
                    "color": title_color,
                },
                "data": [{"value": score_pct, "name": label}],
            }
        ]
    }


def _line_option(incidents: list[dict], is_dark: bool) -> dict:
    axis_color = "#94a3b8" if is_dark else "#71717a"
    grid_color = "#1e293b" if is_dark else "#f1f0ec"
    line_color = "#818cf8" if is_dark else "#6366f1"
    points = []
    labels = []
    for r in incidents[:12]:
        _, _, err = _parse_telemetry(r["alert_text"])
        labels.append(r["incident_id"])
        points.append(err if err is not None else 0)
    return {
        "tooltip": {"trigger": "axis"},
        "grid": {"left": 36, "right": 16, "top": 20, "bottom": 28},
        "xAxis": {
            "type": "category",
            "data": labels,
            "axisLine": {"show": False},
            "axisTick": {"show": False},
            "axisLabel": {"color": axis_color, "fontSize": 11},
        },
        "yAxis": {
            "type": "value",
            "axisLabel": {"color": axis_color, "fontSize": 11, "formatter": "{value}%"},
            "splitLine": {"lineStyle": {"color": grid_color, "type": "dashed"}},
        },
        "series": [
            {
                "name": "Error rate",
                "type": "line",
                "smooth": True,
                "symbol": "circle",
                "symbolSize": 7,
                "data": points,
                "lineStyle": {"color": line_color, "width": 2.5},
                "itemStyle": {"color": line_color},
                "areaStyle": {
                    "color": {
                        "type": "linear",
                        "x": 0,
                        "y": 0,
                        "x2": 0,
                        "y2": 1,
                        "colorStops": [
                            {"offset": 0, "color": "rgba(99, 102, 241, 0.28)" if is_dark else "rgba(99, 102, 241, 0.22)"},
                            {"offset": 1, "color": "rgba(99, 102, 241, 0.01)"},
                        ],
                    }
                },
            }
        ],
    }


def _bar_option(incidents: list[dict], active_service: str, is_dark: bool) -> dict:
    axis_color = "#94a3b8" if is_dark else "#71717a"
    grid_color = "#1e293b" if is_dark else "#f1f0ec"
    inactive_bar = "#312e81" if is_dark else "#e0e7ff"
    active_bar = "#818cf8" if is_dark else "#4338ca"
    sla_color = "#e2e8f0" if is_dark else "#18181b"
    by_svc: dict[str, list[int]] = {}
    for r in incidents:
        p95, _, _ = _parse_telemetry(r["alert_text"])
        if p95 is not None:
            by_svc.setdefault(r["service"], []).append(p95)
    services = sorted(by_svc)[:10]
    values = []
    for svc in services:
        avg_lat = round(sum(by_svc[svc]) / len(by_svc[svc]))
        is_active = svc == active_service
        values.append({
            "value": avg_lat,
            "itemStyle": {
                "color": active_bar if is_active else inactive_bar,
                "borderRadius": [8, 8, 0, 0],
            },
        })
    return {
        "tooltip": {"trigger": "axis", "axisPointer": {"type": "shadow"}},
        "grid": {"left": 48, "right": 16, "top": 24, "bottom": 36},
        "xAxis": {
            "type": "category",
            "data": services,
            "axisLine": {"show": False},
            "axisTick": {"show": False},
            "axisLabel": {"color": axis_color, "fontSize": 11, "interval": 0, "rotate": 18},
        },
        "yAxis": {
            "type": "value",
            "axisLabel": {"color": axis_color, "fontSize": 11, "formatter": "{value}ms"},
            "splitLine": {"lineStyle": {"color": grid_color, "type": "dashed"}},
        },
        "series": [
            {
                "name": "Avg p95 latency (ms)",
                "type": "bar",
                "barMaxWidth": 34,
                "data": values,
                "markLine": {
                    "symbol": "none",
                    "lineStyle": {"color": sla_color, "type": "dashed", "width": 1.2},
                    "label": {"formatter": "SLA 1500ms", "position": "insideStartTop", "color": sla_color},
                    "data": [{"yAxis": 1500}],
                },
            }
        ],
    }


def show_review(iid: str, info: dict) -> None:
    revision = info["review_id"]
    with st.expander("Observed metrics and retrieval evidence"):
        st.json(info.get("metrics", {}))
        for rank, (name, hit) in enumerate(info.get("matches", {}).items(), 1):
            st.text(f"{rank}. {name} / {hit.get('best_matching_section', 'No section')}")
            st.caption(", ".join(hit.get("matched_terms", [])))
            st.text(hit.get("snippet", ""))
        st.text(info["ticket_draft"]["description"])
    a, candidates, draft = info["analysis"], info["candidates"], info["ticket_draft"]

    if a.get("declined"):
        st.error(
            "Evidence was insufficient for a reliable recommendation, "
            "rather than forcing a guess. Keep the default to file a manual triage escalation ticket, "
            "or pick a runbook on the right to override.",
            title="Manual triage recommended",
            icon=":material/warning:",
        )
    elif a["confidence"] == "low" or not a["valid"]:
        st.warning(
            "The model is unsure or its answer failed validation. Check the evidence and consider "
            "choosing a different runbook before approving.",
            title="Low confidence or validation issue",
            icon=":material/gpp_maybe:",
        )

    left_col, right_col = st.columns([1.15, 1], gap="large")

    with left_col:
        st.subheader("Investigation findings", icon=":material/analytics:")

        m1, m2, m3 = st.columns(3)
        suggestion = "NONE" if a.get("declined") else a["runbook"]
        m1.metric(
            "Suggested runbook",
            suggestion,
            border=True,
            help="Runbook selected by the model from the top 5 hybrid-search candidates.",
        )
        m2.metric(
            "Confidence",
            a["confidence"].capitalize(),
            border=True,
            help="Model self-reported confidence (low confidence triggers one automatic retry).",
        )
        m3.metric(
            "Grounded evidence",
            f"{a['grounded_evidence']} ({'valid' if a['valid'] else 'invalid'})",
            border=True,
            help="Quoted log lines verified to exist verbatim in the incident logs.",
        )

        with st.container(border=True):
            st.markdown("**Root cause hypothesis**")
            st.write(a["root_cause"])

        tab_evidence, tab_comparison, tab_logs = st.tabs([
            f"Quoted evidence ({len(a['evidence'])})",
            "Candidate comparison",
            f"All log lines ({len(info.get('logs', []))})",
        ])
        with tab_evidence:
            for i, line in zip(a["citations"], a["evidence"]):
                st.caption(f"Log line {i}")
                st.code(line, language=None)
        with tab_comparison:
            st.write(a["comparison"])
        with tab_logs:
            st.code("\n".join(f"{i}. {line}" for i, line in enumerate(info.get("logs", []), 1)), language=None)

    with right_col:
        with st.container(border=True):
            st.subheader("Human review & ticket approval", icon=":material/fact_check:")
            names = list(candidates)  # retrieval order, best first
            options = names if a["runbook"] in names else [a["runbook"]] + names

            def label(name: str) -> str:
                if name not in names:
                    return "Escalate to manual triage (no runbook matched)" if name == "NONE" else name
                tags = []
                if name == names[0]:
                    tags.append("top retrieval")
                if name == a["runbook"]:
                    tags.append("model's pick")
                return name + (f"  ({', '.join(tags)})" if tags else "")

            runbook = st.selectbox(
                "Runbook to file the ticket against",
                options,
                index=options.index(a["runbook"]),
                format_func=label,
                key=f"runbook_{revision}",
                help="Pick any of the 5 retrieved runbooks; fix steps below update automatically.",
            )
            if a.get("declined"):
                st.caption(
                    "The model declined to pick a candidate; this dropdown lets you override that "
                    "and file against a specific runbook instead of escalating."
                )

            with st.container(border=True):
                st.markdown("**Fix steps** *(copied verbatim from the runbook file)*")
                steps = candidates.get(
                    runbook,
                    ["No candidate runbook matched the evidence well enough. Escalate to manual triage."],
                )
                for idx, step in enumerate(steps, start=1):
                    st.markdown(f"{idx}. {step}")

            title = st.text_input(
                "Ticket title",
                value=draft["title"],
                max_chars=120,
                key=f"title_{revision}",
                help="Editable summary for the filed ticket (5–120 characters).",
            )
            st.caption(f"{len(title.strip())}/120 characters")

            reason = st.text_area("Review notes (required for a correction)", max_chars=500, key=f"note_{revision}")
            review = {"review_id": revision, "reason": reason}
            approve_col, reject_col = st.columns(2)
            if approve_col.button(
                "Approve and create ticket", key=f"approve_{revision}",
                type="primary",
                icon=":material/check_circle:",
                width="stretch",
            ):
                body = {**review, "approved": True}
                if runbook != a["runbook"]:
                    body["runbook"] = runbook
                if title != draft["title"]:
                    body["title"] = title
                api("POST", f"/incidents/{iid}/decision", json=body)
                st.rerun()
            if reject_col.button(
                "Reject (no ticket)", key=f"reject_{revision}",
                icon=":material/cancel:",
                width="stretch",
            ):
                api("POST", f"/incidents/{iid}/decision", json={**review, "approved": False})
                st.rerun()


def show_outcome(info: dict) -> None:
    outcome = info["outcome"]
    if outcome in ("ticket_created", "already_filed"):
        ticket = info["ticket"]
        st.success(
            f"{ticket['ticket_id']} ({outcome.replace('_', ' ')}): {ticket['title']}",
            icon=":material/confirmation_number:",
        )
        with st.container(border=True):
            with st.container(horizontal=True):
                st.badge(ticket["ticket_id"], icon=":material/confirmation_number:", color="green")
                st.badge(ticket["severity"], color=SEVERITY_COLORS.get(ticket["severity"], "gray"))
                st.badge(ticket.get("status", "open"), color="blue")
            st.code(ticket["description"], language=None)
    elif outcome == "rejected":
        st.info("Rejected. No ticket was created.", icon=":material/block:")
    else:
        st.error(f"Ticket could not be created ({outcome}). See the trace below.", icon=":material/error:")


incidents = api("GET", "/incidents")
by_id = {row["incident_id"]: row for row in incidents}
counts = {k: sum(1 for r in incidents if r["status"] == k) for k in ("new", "awaiting_approval", "done")}
p1_count = sum(1 for r in incidents if r["severity"] == "P1")
triaged_count = counts["awaiting_approval"] + counts["done"]
triage_pct = round(100 * triaged_count / len(incidents)) if incidents else 0

with st.sidebar:
    st.markdown("### :material/troubleshoot: Incident Copilot")
    if st.button("Refresh queue", type="primary", icon=":material/refresh:", width="stretch"):
        st.rerun()

    st.caption("FILTERS")
    status_filter = st.pills(
        "Filter by status",
        options=["All", "new", "awaiting_approval", "done"],
        default="All",
        format_func=lambda s: STATUS_META[s][0] if s in STATUS_META else "All",
    )
    filtered_ids = [
        r["incident_id"] for r in incidents
        if status_filter in (None, "All") or r["status"] == status_filter
    ] or list(by_id)

    iid = st.selectbox(
        "Select incident",
        filtered_ids,
        key="incident",
        format_func=lambda i: (
            f"{i}  |  {by_id[i]['service']}  |  {by_id[i]['severity']}  |  "
            f"{STATUS_META.get(by_id[i]['status'], (by_id[i]['status'],))[0]}"
        ),
    )

    st.caption("QUEUE SUMMARY")
    c1, c2 = st.columns(2)
    c1.metric("New", counts["new"], border=True)
    c2.metric("Review", counts["awaiting_approval"], border=True)
    c3, c4 = st.columns(2)
    c3.metric("Done", counts["done"], border=True)
    c4.metric("P1", p1_count, border=True)

row = by_id[iid]
info = api("GET", f"/incidents/{iid}")
status_label, status_icon, status_color = STATUS_META.get(
    info["status"], (info["status"], ":material/help:", "gray")
)

is_dark = getattr(st.context.theme, "type", "light") == "dark"

with st.container(border=True):
    brand_col, meta_col = st.columns([3.5, 1.5], vertical_alignment="center")
    with brand_col:
        with st.container(horizontal=True, vertical_alignment="center"):
            st.badge("Incident Copilot", icon=":material/shield_with_heart:", color="orange")
            st.badge("Human-in-the-loop SRE", icon=":material/verified_user:", color="blue")
        st.title("Incident Copilot", anchor=False)
        st.caption("AI-assisted incident triage — retrieval ranks candidates, the model explains the evidence, and your team approves every ticket.")
    with meta_col:
        with st.container(horizontal=True, horizontal_alignment="right"):
            st.badge(f"{len(incidents)} incidents", icon=":material/dataset:", color="gray")
            st.badge(f"{p1_count} P1", icon=":material/priority_high:", color="red")

# Bento dashboard grid matching light operational layout
left_dash, right_dash = st.columns([1, 2.1], gap="medium")

with left_dash:
    with st.container(border=True):
        st.markdown("**Triage progress**")
        st.echarts_chart(
            _gauge_option(triage_pct, f"{triaged_count} / {len(incidents)} triaged", is_dark),
            height=220,
            alt="Gauge showing percentage of incidents triaged",
        )

    with st.container(border=True):
        st.markdown("**Areas to address**")
        priority_items = [r for r in incidents if r["status"] != "done"][:4]
        if not priority_items:
            st.caption("All incidents have been reviewed.")
        for item in priority_items:
            with st.container(horizontal=True):
                st.badge(item["incident_id"], color="gray")
                st.badge(item["severity"], color=SEVERITY_COLORS.get(item["severity"], "gray"))
                st.markdown(f"**{item['service']}**")
            st.caption(item["alert_text"][:72] + ("..." if len(item["alert_text"]) > 72 else ""))

with right_dash:
    top_left, top_right = st.columns(2, gap="medium")

    with top_left:
        with st.container(border=True):
            st.markdown("**Queue overview**")
            st.metric(
                "Total open incidents",
                f"{len(incidents)}",
                delta=f"{p1_count} P1 critical",
                delta_color="inverse",
                border=False,
            )
            sub1, sub2 = st.columns(2)
            sub1.metric("Awaiting review", counts["awaiting_approval"], border=True)
            sub2.metric("Completed", counts["done"], border=True)

    with top_right:
        with st.container(border=True):
            st.markdown("**Error rate across incidents**")
            st.echarts_chart(
                _line_option(incidents, is_dark),
                height=195,
                alt="Line chart of error rates across recent incidents",
            )

    with st.container(border=True):
        st.markdown(f"**Service p95 latency** *(highlighted: {row['service']})*")
        st.echarts_chart(
            _bar_option(incidents, row["service"], is_dark),
            height=230,
            alt="Bar chart of average p95 latency by service with 1500ms SLA line",
        )

# Active incident triage section
st.subheader(f"Active incident: {iid}", icon=":material/bolt:")

with st.container(border=True):
    with st.container(horizontal=True):
        st.badge(iid, icon=":material/bolt:", color="gray")
        st.badge(row["service"], icon=":material/dns:", color="blue")
        st.badge(row["severity"], color=SEVERITY_COLORS.get(row["severity"], "gray"))
        st.badge(status_label, icon=status_icon, color=status_color)
    st.write(row["alert_text"])

    p95, base, err_pct = _parse_telemetry(row["alert_text"])
    if p95 is not None or err_pct is not None:
        t1, t2, t3 = st.columns(3)
        if p95 is not None and base is not None:
            t1.metric(
                "p95 latency",
                f"{p95:,} ms",
                delta=f"+{p95 - base:,} ms vs {base} ms baseline",
                delta_color="inverse",
                border=True,
            )
        if err_pct is not None:
            t2.metric(
                "Error rate",
                f"{err_pct}%",
                delta="Elevated" if err_pct > 0 else "Normal",
                delta_color="inverse" if err_pct > 0 else "off",
                border=True,
            )
        t3.metric("Affected service", row["service"], border=True)

if info["status"] == "new":
    with st.container(border=True):
        st.markdown("**Ready to investigate**")
        st.caption(
            "Running an investigation gathers the alert, metrics, and logs via MCP, retrieves the top 5 "
            "runbooks via hybrid search, drafts a root-cause hypothesis, and pauses for your approval."
        )
        if st.button("Investigate incident", type="primary", icon=":material/play_arrow:"):
            with st.status("Running investigation workflow...", expanded=True) as status_box:
                st.write("Gathering alert, metrics, and logs via MCP...")
                st.write("Searching runbook knowledge base and past incidents...")
                st.write("Analyzing evidence and drafting ticket for review...")
                api("POST", f"/incidents/{iid}/investigate")
                status_box.update(label="Investigation ready for review", state="complete", expanded=False)
            st.rerun()
elif info["status"] == "awaiting_approval":
    show_review(iid, info)
    if st.button("Discard draft and reset (admin)", key="discard"):
        api("DELETE", f"/incidents/{iid}")
        st.rerun()
else:
    if info["status"] == "unknown":
        st.warning("This incident has an incomplete run. Reset it to investigate again.", icon=":material/warning:")
    else:
        show_outcome(info)
    if st.button("Reset this incident (tickets are kept)", icon=":material/restart_alt:"):
        api("DELETE", f"/incidents/{iid}")
        st.rerun()

if info.get("trace"):
    with st.expander("Workflow trace", icon=":material/account_tree:"):
        for idx, step in enumerate(info["trace"], start=1):
            st.text(f"{idx}. {step}")
