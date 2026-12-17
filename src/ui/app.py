r"""Review screen for the incident triage copilot.

Start the API first (uvicorn src.api.main:app --port 8000), then in a second terminal:
    streamlit run src/ui/app.py
"""
import os

import httpx
import streamlit as st

API = os.getenv("API_URL", "http://127.0.0.1:8000")

st.set_page_config(page_title="Incident triage copilot", layout="wide")


def api(method: str, path: str, **kwargs):
    try:
        response = httpx.request(method, API + path, timeout=300, **kwargs)
    except httpx.HTTPError as e:
        st.error(f"Cannot reach the API at {API}. Is it running? ({type(e).__name__})")
        st.stop()
    if response.status_code >= 400:
        detail = response.json().get("detail", response.text) if response.content else response.status_code
        st.error(f"API error {response.status_code}: {detail}")
        st.stop()
    return response.json()


def show_review(iid: str, info: dict) -> None:
    a, candidates, draft = info["analysis"], info["candidates"], info["ticket_draft"]

    if a.get("declined"):
        st.error("The model judged that **none of the 5 candidate runbooks** fit the evidence well "
                 "enough, rather than forcing a guess. Keep the default to file a manual triage "
                 "escalation ticket, or pick a runbook below to override.")
    elif a["confidence"] == "low" or not a["valid"]:
        st.warning("The model is unsure or its answer failed validation. Check the evidence "
                   "and consider choosing a different runbook before approving.")
    suggestion = "NONE (declined)" if a.get("declined") else f"`{a['runbook']}`"
    st.markdown(f"**Model suggestion:** {suggestion} &nbsp; confidence: **{a['confidence']}** "
                f"&nbsp; answer valid: **{a['valid']}** &nbsp; grounded evidence: **{a['grounded_evidence']}**")
    st.markdown("**Root cause hypothesis**")
    st.write(a["root_cause"])
    st.markdown("**Evidence quoted from the logs**")
    for line in a["evidence"]:
        st.code(line, language=None)
    with st.expander("Model's comparison of the candidates"):
        st.write(a["comparison"])
    with st.expander("All log lines"):
        st.code("\n".join(info["logs"]), language=None)

    st.divider()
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

    runbook = st.selectbox("Runbook to file the ticket against", options,
                           index=options.index(a["runbook"]), format_func=label, key=f"runbook_{iid}")
    if a.get("declined"):
        st.caption("The model declined to pick a candidate; this dropdown lets you override that "
                   "and file against a specific runbook instead of escalating.")
    st.markdown("**Fix steps** (copied from the runbook file, not written by the model)")
    for step in candidates.get(runbook, ["No candidate runbook matched the evidence well enough. Escalate to manual triage."]):
        st.markdown(f"- {step}")
    title = st.text_input("Ticket title", value=draft["title"], key=f"title_{iid}")

    approve_col, reject_col = st.columns(2)
    if approve_col.button("Approve and create ticket", type="primary"):
        body = {"approved": True}
        if runbook != a["runbook"]:
            body["runbook"] = runbook
        if title != draft["title"]:
            body["title"] = title
        api("POST", f"/incidents/{iid}/decision", json=body)
        st.rerun()
    if reject_col.button("Reject (no ticket)"):
        api("POST", f"/incidents/{iid}/decision", json={"approved": False})
        st.rerun()


def show_outcome(info: dict) -> None:
    outcome = info["outcome"]
    if outcome in ("ticket_created", "already_filed"):
        ticket = info["ticket"]
        st.success(f"{ticket['ticket_id']} ({outcome.replace('_', ' ')}): {ticket['title']}")
        st.code(ticket["description"], language=None)
    elif outcome == "rejected":
        st.info("Rejected. No ticket was created.")
    else:
        st.error(f"Ticket could not be created ({outcome}). See the trace below.")


st.title("Incident triage copilot")
st.caption("The model suggests. A human decides. A ticket is only created after you approve.")

incidents = api("GET", "/incidents")
by_id = {row["incident_id"]: row for row in incidents}
iid = st.sidebar.selectbox(
    "Incident", list(by_id), key="incident",
    format_func=lambda i: f"{i}  |  {by_id[i]['service']}  |  {by_id[i]['severity']}  |  {by_id[i]['status']}")

row = by_id[iid]
info = api("GET", f"/incidents/{iid}")
st.subheader(f"{iid} - {row['service']} - {row['severity']}")
st.write(row["alert_text"])

if info["status"] == "new":
    st.info("Not investigated yet.")
    if st.button("Investigate", type="primary"):
        with st.spinner("Gathering evidence, reading runbooks and asking the model (about a minute)..."):
            api("POST", f"/incidents/{iid}/investigate")
        st.rerun()
elif info["status"] == "awaiting_approval":
    show_review(iid, info)
else:
    if info["status"] == "unknown":
        st.warning("This incident has an incomplete run. Reset it to investigate again.")
    else:
        show_outcome(info)
    if st.button("Reset this incident (tickets are kept)"):
        api("DELETE", f"/incidents/{iid}")
        st.rerun()

if info.get("trace"):
    with st.expander("Workflow trace"):
        for step in info["trace"]:
            st.text(step)