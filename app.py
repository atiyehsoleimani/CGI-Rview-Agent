import json
import os
import re
import time
from pathlib import Path

import pandas as pd
import plotly.express as px
import requests
import streamlit as st
from openai import OpenAI

st.set_page_config(page_title="Hotel Review Triage & Jira Hub", layout="wide")
st.title("🏨 Hotel Review-to-Action & Jira Ticket Hub")
st.caption("Powered by local `qwen3.5:4b` via Ollama • Includes visual triage analytics, department efficiency tracking, and Jira ticket generation")

CACHE_FILE = Path("triage_cache.json")

client = OpenAI(
    base_url="http://localhost:11434/v1",
    api_key="ollama",
)


def _mock_analyze_review(review_text: str) -> dict:
    text_lower = review_text.lower()
    if any(k in text_lower for k in ["wi-fi", "wifi", "tv", "air conditioning", "keycard"]):
        return {
            "topic": "Technical",
            "urgency": "High",
            "department": "IT Support",
            "suggested_solution": "Dispatch technician to room immediately to reset network/hardware and verify fix.",
            "draft_response": "Dear Guest, we sincerely apologize for the technical issue during your stay. Our IT team is addressing this right away.",
        }
    if any(k in text_lower for k in ["charged", "refund", "fee"]):
        return {
            "topic": "Billing",
            "urgency": "High",
            "department": "Finance",
            "suggested_solution": "Audit folio against booking terms and process a refund for any duplicate or unagreed fee.",
            "draft_response": "Dear Guest, we apologize for the billing discrepancy. Our finance team is reviewing your invoice and will follow up promptly.",
        }
    if any(k in text_lower for k in ["room service", "luggage", "shuttle", "housekeeping"]):
        return {
            "topic": "Logistics",
            "urgency": "Medium",
            "department": "Operations",
            "suggested_solution": "Trace service delay root cause with shift lead and update SOP handoffs.",
            "draft_response": "Dear Guest, we regret the delay in service. We have logged your feedback with our operations team to improve response times.",
        }
    if any(k in text_lower for k in ["pool", "gym", "elevator", "walls"]):
        return {
            "topic": "Facilities",
            "urgency": "Medium",
            "department": "Maintenance",
            "suggested_solution": "Log preventive/corrective maintenance order and update live facility status for guests.",
            "draft_response": "Dear Guest, we apologize for the facility inconvenience during your visit. Our maintenance team is working on resolution.",
        }
    return {
        "topic": "General Praise",
        "urgency": "Low",
        "department": "Management",
        "suggested_solution": "Share positive feedback with department heads for staff recognition.",
        "draft_response": "Thank you for your kind review! We are delighted you enjoyed your stay and hope to welcome you back soon.",
    }


def _parse_json_response(raw_content: str) -> dict:
    cleaned = re.sub(r"<think>.*?</think>", "", raw_content, flags=re.DOTALL).strip()
    cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", cleaned, flags=re.MULTILINE).strip()
    match = re.search(r"\{.*\}", cleaned, flags=re.DOTALL)
    payload = match.group(0) if match else cleaned
    return json.loads(payload)


def analyze_review_with_ai(review_text: str, use_mock_only: bool = False) -> dict:
    if use_mock_only:
        time.sleep(0.02)
        return _mock_analyze_review(review_text)

    prompt = f"""
    You are an expert hotel manager triage system. Analyze this review: "{review_text}"
    Output a JSON object with exact keys:
    - "topic": one of ["Technical", "Billing", "Logistics", "Facilities", "General Praise"]
    - "urgency": one of ["High", "Medium", "Low"]
    - "department": one of ["IT Support", "Finance", "Operations", "Maintenance", "Management"]
    - "suggested_solution": 1 concise sentence
    - "draft_response": polite email to the guest
    Return ONLY valid JSON.
    """
    try:
        response = client.chat.completions.create(
            model="qwen3.5:4b",
            messages=[{"role": "user", "content": prompt}],
            response_format={"type": "json_object"},
        )
        content = response.choices[0].message.content or ""
        data = _parse_json_response(content)
        return {
            "topic": data.get("topic", "General Praise"),
            "urgency": data.get("urgency", "Low"),
            "department": data.get("department", "Management"),
            "suggested_solution": data.get("suggested_solution", "Review and follow up with guest."),
            "draft_response": data.get("draft_response", "Thank you for your feedback."),
        }
    except Exception:
        time.sleep(0.02)
        return _mock_analyze_review(review_text)


def build_jira_payload(
    row: pd.Series,
    custom_summary: str | None = None,
    custom_solution: str | None = None,
) -> dict:
    priority_map = {"High": "High", "Medium": "Medium", "Low": "Low"}
    project_key = os.getenv("JIRA_PROJECT_KEY", "HTL")
    summary = custom_summary or f"[{row['urgency']}][{row['topic']}] {row['review_id']} - {row['customer_name']}"
    solution = custom_solution or row["suggested_solution"]

    description_text = (
        f"Review ID: {row['review_id']}\n"
        f"Date: {row['date']}\n"
        f"Guest: {row['customer_name']} (Rating: {row['rating']}/5)\n"
        f"Assigned Department: {row['department']}\n"
        f"Topic: {row['topic']} | Urgency: {row['urgency']}\n\n"
        f"Guest Review:\n{row['review_text']}\n\n"
        f"Recommended Action:\n{solution}\n\n"
        f"Draft Guest Reply:\n{row['draft_response']}"
    )

    return {
        "fields": {
            "project": {"key": project_key},
            "summary": summary[:250],
            "description": description_text,
            "issuetype": {"name": "Bug" if row["urgency"] == "High" else "Task"},
            "priority": {"name": priority_map.get(row["urgency"], "Medium")},
            "labels": [
                "hotel-triage",
                f"topic-{row['topic'].lower().replace(' ', '-')}",
                f"dept-{row['department'].lower().replace(' ', '-')}",
            ],
        }
    }


def send_to_jira_or_mock(payload: dict, review_id: str) -> tuple[bool, str]:
    jira_url = os.getenv("JIRA_BASE_URL", "").rstrip("/")
    jira_email = os.getenv("JIRA_USER_EMAIL", "")
    jira_token = os.getenv("JIRA_API_TOKEN", "")

    if jira_url and jira_email and jira_token:
        try:
            resp = requests.post(
                f"{jira_url}/rest/api/2/issue",
                json=payload,
                auth=(jira_email, jira_token),
                headers={"Accept": "application/json", "Content-Type": "application/json"},
                timeout=10,
            )
            if resp.status_code in (200, 201):
                key = resp.json().get("key", "CREATED")
                return True, f"Created live Jira issue **{key}**"
            return False, f"Jira API error ({resp.status_code}): {resp.text[:200]}"
        except Exception as exc:
            return False, f"Jira request failed: {exc}"

    demo_key = f"{payload['fields']['project']['key']}-{abs(hash(review_id)) % 900 + 100}"
    return (
        True,
        f"Generated Jira ticket **{demo_key}** (Demo Mode — set `JIRA_BASE_URL`, `JIRA_USER_EMAIL`, `JIRA_API_TOKEN` for live creation)",
    )


def load_cache() -> dict:
    if CACHE_FILE.exists():
        try:
            return json.loads(CACHE_FILE.read_text(encoding="utf-8"))
        except Exception:
            return {}
    return {}


def save_cache(cache_data: dict) -> None:
    CACHE_FILE.write_text(json.dumps(cache_data, indent=2), encoding="utf-8")


@st.cache_data
def load_reviews_csv() -> pd.DataFrame:
    try:
        return pd.read_csv("hotel_reviews.csv")
    except FileNotFoundError:
        return pd.DataFrame()


# --- SESSION STATE INIT ---
if "jira_tickets" not in st.session_state:
    st.session_state["jira_tickets"] = {}
if "quick_urgency" not in st.session_state:
    st.session_state["quick_urgency"] = ["High", "Medium", "Low"]

# --- SIDEBAR CONTROLS ---
with st.sidebar:
    st.header("⚙️ Triage & Demo Controls")
    sample_size = st.slider("Reviews to analyze", min_value=10, max_value=100, value=25, step=5)
    use_mock_only = st.checkbox("Use instant mock AI (skip Ollama)", value=False)
    use_disk_cache = st.checkbox("Use disk cache (`triage_cache.json`)", value=True)

    if st.button("🔄 Re-run Analysis", use_container_width=True):
        st.session_state.pop("processed_df", None)
        if not use_disk_cache and CACHE_FILE.exists():
            CACHE_FILE.unlink()
        st.rerun()

    st.divider()
    st.caption("Optional Live Jira Env Vars:")
    st.code("JIRA_BASE_URL\nJIRA_USER_EMAIL\nJIRA_API_TOKEN\nJIRA_PROJECT_KEY", language="text")

df_raw = load_reviews_csv()
if df_raw.empty:
    st.warning("`hotel_reviews.csv` not found. Run `python generate_data.py` first.")
    st.stop()

df_subset = df_raw.head(sample_size).copy()

# --- PROCESS REVIEWS ---
if "processed_df" not in st.session_state or len(st.session_state["processed_df"]) != sample_size:
    cache = load_cache() if use_disk_cache else {}
    progress = st.progress(0)
    status = st.empty()
    rows_out = []

    for _, row in df_subset.iterrows():
        cache_key = f"{row['review_id']}::{row['review_text']}::mock={use_mock_only}"
        if use_disk_cache and cache_key in cache:
            ai = cache[cache_key]
        else:
            status.text(f"Analyzing {len(rows_out) + 1} of {len(df_subset)} ({row['review_id']})...")
            ai = analyze_review_with_ai(row["review_text"], use_mock_only=use_mock_only)
            if use_disk_cache:
                cache[cache_key] = ai

        rows_out.append({
            "review_id": row["review_id"],
            "date": row["date"],
            "customer_name": row["customer_name"],
            "rating": int(row["rating"]),
            "review_text": row["review_text"],
            **ai,
        })
        progress.progress(len(rows_out) / len(df_subset))

    if use_disk_cache:
        save_cache(cache)

    progress.empty()
    status.empty()
    st.session_state["processed_df"] = pd.DataFrame(rows_out)

df = st.session_state["processed_df"]

# --- QUICK ACTION BUTTON BAR ---
b1, b2, b3, b4 = st.columns(4)
with b1:
    if st.button("🚨 Show High Urgency Only", use_container_width=True):
        st.session_state["quick_urgency"] = ["High"]
with b2:
    if st.button("📋 Show All Urgencies", use_container_width=True):
        st.session_state["quick_urgency"] = ["High", "Medium", "Low"]
with b3:
    if st.button("🎟️ Generate Jira for All High Urgency", use_container_width=True):
        high_rows = df[df["urgency"] == "High"]
        for _, hrow in high_rows.iterrows():
            if hrow["review_id"] not in st.session_state["jira_tickets"]:
                payload = build_jira_payload(hrow)
                ok, msg = send_to_jira_or_mock(payload, hrow["review_id"])
                st.session_state["jira_tickets"][hrow["review_id"]] = {"ok": ok, "msg": msg, "payload": payload}
        st.toast(f"Processed {len(high_rows)} High Urgency Jira tickets!")
with b4:
    all_jira_list = [v["payload"] for v in st.session_state["jira_tickets"].values()]
    st.download_button(
        label=f"⬇️ Export Jira JSON ({len(all_jira_list)})",
        data=json.dumps(all_jira_list, indent=2),
        file_name="jira_tickets_export.json",
        mime="application/json",
        use_container_width=True,
    )

# --- KPI METRICS ---
m1, m2, m3, m4, m5 = st.columns(5)
high_count = int((df["urgency"] == "High").sum())
avg_rating = df["rating"].mean()
saved_mins = len(df) * 4
jira_created_count = sum(1 for v in st.session_state["jira_tickets"].values() if v["ok"])

m1.metric("Analyzed Reviews", len(df))
m2.metric("High Urgency", high_count)
m3.metric("Avg Guest Rating", f"{avg_rating:.2f} / 5")
m4.metric("Est. Time Saved", f"{saved_mins} min")
m5.metric("Jira Tickets Ready", jira_created_count)

st.divider()

# --- MEANINGFUL VISUALIZATIONS ---
st.subheader("📈 Triage & Risk Analytics")

v1, v2 = st.columns(2)

with v1:
    st.markdown("**1. Urgency vs. Topic Matrix (Risk Concentration)**")
    urgency_topic_ct = pd.crosstab(df["topic"], df["urgency"])
    for col_name in ["High", "Medium", "Low"]:
        if col_name not in urgency_topic_ct.columns:
            urgency_topic_ct[col_name] = 0
    st.bar_chart(urgency_topic_ct[["High", "Medium", "Low"]])

with v2:
    st.markdown("**2. Daily Review Volume & High-Urgency Spikes**")
    daily_df = df.copy()
    daily_df["date"] = pd.to_datetime(daily_df["date"])
    trend = pd.DataFrame({
        "Total Reviews": daily_df.groupby("date").size(),
        "High Urgency": daily_df[daily_df["urgency"] == "High"].groupby("date").size(),
    }).fillna(0).sort_index()
    st.line_chart(trend)

v3, v4 = st.columns(2)

with v3:
    st.markdown("**3. Workload by Department & Urgency**")
    dept_urgency_ct = pd.crosstab(df["department"], df["urgency"])
    for col_name in ["High", "Medium", "Low"]:
        if col_name not in dept_urgency_ct.columns:
            dept_urgency_ct[col_name] = 0
    st.bar_chart(dept_urgency_ct[["High", "Medium", "Low"]])

with v4:
    st.markdown("**4. Average Star Rating by Topic**")
    rating_by_topic = df.groupby("topic")["rating"].mean().sort_values(ascending=False)
    st.bar_chart(rating_by_topic)

# --- 3-MONTH HIGH-URGENCY COMPLAINT ROUTING & DEPARTMENT EFFICIENCY ---
st.divider()
st.subheader("🔍 3-Month High-Urgency Complaint Routing & Department Efficiency")

df_eff = df.copy()
df_eff["date"] = pd.to_datetime(df_eff["date"])
max_date = df_eff["date"].max()
three_months_ago = max_date - pd.DateOffset(months=3)
df_3m = df_eff[df_eff["date"] >= three_months_ago].copy()

high_df = df_3m[df_3m["urgency"] == "High"].copy()
if high_df.empty:
    high_df = df_3m[df_3m["topic"] != "General Praise"].copy()

top4_topics = high_df["topic"].value_counts().nlargest(4).index.tolist()
top4_df = high_df[high_df["topic"].isin(top4_topics)].copy()
top4_df["month"] = top4_df["date"].dt.to_period("M").astype(str)

if not top4_df.empty:
    c_left, c_right = st.columns([1.3, 1])

    with c_left:
        st.markdown("**1. 3-Month High-Urgency Complaints by Department (Efficiency Trend)**")
        dept_month = (
            top4_df.groupby(["month", "department", "topic"])
            .size()
            .reset_index(name="complaints")
        )
        fig_trend = px.bar(
            dept_month,
            x="month",
            y="complaints",
            color="topic",
            facet_col="department",
            barmode="stack",
            labels={"month": "Month", "complaints": "High-Urgency Complaints", "topic": "Topic"},
            height=380,
        )
        fig_trend.update_layout(margin=dict(t=40, b=20, l=10, r=10))
        st.plotly_chart(fig_trend, use_container_width=True)

    with c_right:
        st.markdown("**2. Top 4 High-Urgency Topics Routed to Departments**")
        routing_ct = pd.crosstab(top4_df["topic"], top4_df["department"])
        fig_heat = px.imshow(
            routing_ct,
            text_auto=True,
            aspect="auto",
            color_continuous_scale="Reds",
            labels={"x": "Assigned Department", "y": "Top 4 High-Urgency Topics", "color": "Routed Count"},
            height=380,
        )
        fig_heat.update_layout(margin=dict(t=40, b=20, l=10, r=10))
        st.plotly_chart(fig_heat, use_container_width=True)

    st.markdown("**3. Department Complaint Rate Change & Efficiency Status (Last 3 Months)**")
    monthly_dept_pivot = (
        top4_df.groupby(["department", "month"])
        .size()
        .unstack(fill_value=0)
        .sort_index(axis=1)
    )

    if monthly_dept_pivot.shape[1] >= 2:
        first_m = monthly_dept_pivot.columns[0]
        last_m = monthly_dept_pivot.columns[-1]
        summary_rows = []

        for dept, row_vals in monthly_dept_pivot.iterrows():
            start_val = int(row_vals[first_m])
            end_val = int(row_vals[last_m])
            total_val = int(row_vals.sum())
            if start_val > 0:
                pct_change = ((end_val - start_val) / start_val) * 100
            else:
                pct_change = 100.0 if end_val > 0 else 0.0

            if pct_change > 10:
                status = "🔴 Needs Intervention (Rising Complaints)"
            elif pct_change < -10:
                status = "🟢 Improved (Declining Complaints)"
            else:
                status = "🟡 Stagnant (No Material Change)"

            summary_rows.append({
                "Department": dept,
                f"Start ({first_m})": start_val,
                f"End ({last_m})": end_val,
                "3-Month Total": total_val,
                "Rate Change (%)": f"{pct_change:+.1f}%",
                "Efficiency Status": status,
            })

        kpi_dept_df = pd.DataFrame(summary_rows).sort_values(by="3-Month Total", ascending=False)
        st.dataframe(kpi_dept_df, use_container_width=True, hide_index=True)

        worst_row = kpi_dept_df.iloc[0]
        st.error(
            f"⚠️ **Efficiency Alert:** **{worst_row['Department']}** logged **{worst_row['3-Month Total']}** high-urgency complaints "
            f"with a rate change of **{worst_row['Rate Change (%)']}** and requires immediate operational review."
        )
    else:
        st.info("At least two distinct months of complaint data are needed to compute month-over-month rate change.")
else:
    st.info("No high-urgency complaints available in the selected sample for the 3-month efficiency breakdown.")

st.divider()

# --- FILTERED TICKET QUEUE & JIRA GENERATOR ---
st.subheader("🎫 Actionable Tickets & Jira Generator")

f1, f2 = st.columns(2)
with f1:
    selected_urgencies = st.multiselect(
        "Filter by Urgency",
        options=["High", "Medium", "Low"],
        default=[u for u in st.session_state["quick_urgency"] if u in ["High", "Medium", "Low"]],
    )
with f2:
    all_depts = sorted(df["department"].unique().tolist())
    selected_depts = st.multiselect("Filter by Department", options=all_depts, default=all_depts)

filtered = df[df["urgency"].isin(selected_urgencies) & df["department"].isin(selected_depts)]

for _, row in filtered.iterrows():
    rid = row["review_id"]
    badge = "🔴" if row["urgency"] == "High" else ("🟡" if row["urgency"] == "Medium" else "🟢")
    ticket_status = " • 🎟️ Jira Ready" if rid in st.session_state["jira_tickets"] else ""

    with st.expander(f"{badge} [{rid}] {row['topic']} → {row['department']} | {row['customer_name']} ({row['rating']}★){ticket_status}"):
        st.write(f"**Date:** {row['date']} | **Urgency:** {row['urgency']} | **Department:** {row['department']}")
        st.info(f"\"{row['review_text']}\"")

        jira_summary = st.text_input(
            "Jira Issue Summary",
            value=f"[{row['urgency']}][{row['topic']}] {rid} - {row['customer_name']}",
            key=f"sum_{rid}",
        )
        jira_solution = st.text_area(
            "Recommended Action / Resolution Note",
            value=row["suggested_solution"],
            height=70,
            key=f"sol_{rid}",
        )
        st.text_area("Draft Guest Response (Editable)", value=row["draft_response"], height=85, key=f"rep_{rid}")

        c_btn1, c_btn2 = st.columns([1, 2])
        with c_btn1:
            if st.button("🎟️ Generate Jira Ticket", key=f"jira_btn_{rid}", use_container_width=True):
                payload = build_jira_payload(row, custom_summary=jira_summary, custom_solution=jira_solution)
                ok, msg = send_to_jira_or_mock(payload, rid)
                st.session_state["jira_tickets"][rid] = {"ok": ok, "msg": msg, "payload": payload}
                st.rerun()

        if rid in st.session_state["jira_tickets"]:
            t_info = st.session_state["jira_tickets"][rid]
            with c_btn2:
                if t_info["ok"]:
                    st.success(t_info["msg"])
                else:
                    st.error(t_info["msg"])
            with st.expander("View Jira Issue Payload (JSON)"):
                st.json(t_info["payload"])
