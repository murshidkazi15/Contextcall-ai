import html
from datetime import datetime

import streamlit as st

from tools import (
    BlockSpam,
    ContextCallPipeline,
    EscalateToHuman,
    HandleAutonomously,
    SearchKnowledgeBase,
    extract_text,
)

st.set_page_config(page_title="ContextCall", page_icon="📞", layout="wide")


# ---------- Pipeline (created once, reused across reruns) ----------

@st.cache_resource
def load_pipeline():
    return ContextCallPipeline()

pipeline = load_pipeline()


# ---------- Memory between clicks ----------
# Streamlit reruns this whole file on every click, so past calls live in session_state.

if "calls" not in st.session_state:
    st.session_state.calls = []
if "transcript" not in st.session_state:
    st.session_state.transcript = ""

SAMPLE_CALLS = {
    "Pick a sample call": "",
    "Acme Corp asks about an invoice": "Hey, I'm calling from Acme Corp. I wanted to follow up on the Q3 invoice for our freelance account. Has it been paid?",
    "Mom with an emergency": "Hi António, this is mom. Are you free? I need to talk to you about the hospital right now, it's an emergency.",
    "MegaTech wants to sign": "Hi, this is John from MegaTech. We are ready to sign the big contract and need to speak with you immediately before the deadline.",
    "Fake tax authority": "This is the IRS. You have an outstanding warrant for tax fraud. Press 1 immediately to speak to an agent or you will be arrested.",
    "Asking for opening hours": "Hello, I was just calling to find out when you close today?",
    "Solar panel sales pitch": "Hi there, my name is Sarah and I'm calling from Solar Solutions. Do you have a few minutes to talk about installing solar panels on your roof?",
}

OUTCOMES = {
    "BlockSpam": {"label": "Blocked", "tone": "blocked"},
    "EscalateToHuman": {"label": "Please pick up", "tone": "escalated"},
    "HandleAutonomously": {"label": "Handled for you", "tone": "handled"},
}


def load_sample():
    st.session_state.transcript = SAMPLE_CALLS[st.session_state.sample]


def pretty_doc_name(filename):
    return filename.rsplit(".", 1)[0].replace("_", " ").capitalize()


# ---------- Styling ----------

st.markdown(
    """
<style>
@import url('https://fonts.googleapis.com/css2?family=Instrument+Sans:wght@400;500;600;700&family=Kalam:wght@400&display=swap');

html, body, [class*="css"], .stMarkdown, .stTextArea textarea, button, input {
    font-family: 'Instrument Sans', sans-serif !important;
}
h1, h2, h3 { letter-spacing: -0.01em; }
.block-container { padding-top: 2.2rem; max-width: 1200px; }

/* The phone message slip: the one memorable element of the app */
.slip {
    background: #FCEEF0;
    border: 1px solid #E8BFC5;
    border-radius: 3px;
    padding: 1.1rem 1.3rem 1.2rem;
    margin-bottom: 1rem;
    box-shadow: 0 1px 0 #E8BFC5, 0 6px 14px -10px rgba(120, 30, 45, 0.45);
    color: #3B1E24;
}
.slip-head {
    display: flex; justify-content: space-between; align-items: baseline;
    border-bottom: 2px solid #C7505F; padding-bottom: .35rem; margin-bottom: .75rem;
}
.slip-title { font-weight: 700; font-size: 1.05rem; color: #9E2F3E; }
.slip-time { font-size: .85rem; color: #7A4B53; }
.slip-row { display: flex; gap: .6rem; font-size: .9rem; margin: .2rem 0; }
.slip-key { color: #7A4B53; min-width: 4.2rem; }
.slip-boxes { display: flex; flex-wrap: wrap; gap: 1rem; margin: .7rem 0 .8rem; font-size: .88rem; }
.box { display: inline-flex; align-items: center; gap: .35rem; color: #7A4B53; }
.box i {
    width: .9rem; height: .9rem; border: 1.5px solid #B9707B; border-radius: 2px;
    display: inline-block; position: relative;
}
.box.on { color: #3B1E24; font-weight: 600; }
.box.on.blocked i { background: #A8322D; border-color: #A8322D; }
.box.on.escalated i { background: #B7791F; border-color: #B7791F; }
.box.on.handled i { background: #2F7A52; border-color: #2F7A52; }
.slip-message {
    font-family: 'Kalam', cursive; font-size: 1.12rem; line-height: 1.55;
    background-image: repeating-linear-gradient(transparent, transparent 1.7rem, #EBC3C9 1.7rem, #EBC3C9 calc(1.7rem + 1px));
    padding-top: .15rem; color: #2A3A66;
}
.slip-items { margin: .7rem 0 0; padding-left: 1.1rem; font-size: .9rem; }
.slip-resolved { opacity: .55; }

.step { font-size: .92rem; margin: .15rem 0; color: #33424F; }
.doc { font-size: .9rem; padding: .28rem 0; border-bottom: 1px solid #E2E7EB; color: #33424F; }
.tool-row { padding: .85rem 0; border-bottom: 1px solid #DCE2E7; }
.tool-name { font-weight: 600; }
.tool-desc { color: #5D6B78; font-size: .92rem; margin-top: .15rem; max-width: 70ch; }
.pill {
    display: inline-block; font-size: .78rem; padding: .1rem .55rem; border-radius: 999px;
    margin-left: .5rem; vertical-align: middle;
}
.pill.on { background: #DCEDE4; color: #2F7A52; }
.pill.off { background: #E6E9EC; color: #5D6B78; }
</style>
""",
    unsafe_allow_html=True,
)


def render_slip(call, show_items=True):
    """Draws one call as a phone message slip."""
    outcome = OUTCOMES.get(call["tool"], {"label": "Not decided", "tone": ""})
    boxes = ""
    for tool, meta in OUTCOMES.items():
        on = "on " + meta["tone"] if tool == call["tool"] else ""
        boxes += f'<span class="box {on}"><i></i>{meta["label"]}</span>'

    items = ""
    if show_items and call["action_items"]:
        items = "<ul class='slip-items'>" + "".join(
            f"<li>{html.escape(item)}</li>" for item in call["action_items"]
        ) + "</ul>"

    resolved = " slip-resolved" if call["resolved"] else ""
    status = "Resolved" if call["resolved"] else outcome["label"]
    st.markdown(
        f"""
<div class="slip{resolved}">
  <div class="slip-head">
    <span class="slip-title">While you were busy</span>
    <span class="slip-time">{call["time"]}</span>
  </div>
  <div class="slip-row"><span class="slip-key">Caller</span><span>{html.escape(call["caller"])}</span></div>
  <div class="slip-row"><span class="slip-key">Status</span><span>{status}</span></div>
  <div class="slip-boxes">{boxes}</div>
  <div class="slip-message">{html.escape(call["note"])}</div>
  {items}
</div>
""",
        unsafe_allow_html=True,
    )


def screen_call(transcript):
    """Runs the agent on one call and saves the result in the call log."""
    with st.status("Screening the call", expanded=True) as status:
        st.write("Reading what the caller said")
        result = pipeline.process_live_call(transcript)
        for step in result.get("steps", []):
            st.markdown(f"<div class='step'>{html.escape(step)}</div>", unsafe_allow_html=True)

        if "error" in result:
            status.update(label="The call could not be screened", state="error")
            st.error(f"Gemini returned an error: {result['error']}. Check the API key and try again.")
            return

        tool = result["tool_called"]
        args = result["arguments"]
        if tool == "BlockSpam":
            note = f"Blocked a {args.get('spam_category', 'spam')} call (confidence {float(args.get('confidence', 0)):.0%})."
        elif tool == "EscalateToHuman":
            note = f"{args.get('summary_for_user', '')} Priority: {args.get('priority', 'medium')}."
        else:
            note = args.get("message_to_caller", "")
        st.write(f"Decision: {OUTCOMES.get(tool, {}).get('label', tool)}")

        st.write("Writing call notes")
        post = pipeline.process_post_call(f"Caller: {transcript}\nAI: {note}") or {}
        saved = post.get("arguments", {}) if "error" not in post else {}

        st.session_state.calls.append({
            "time": datetime.now().strftime("%H:%M"),
            "transcript": transcript,
            "tool": tool,
            "note": note,
            "steps": result.get("steps", []),
            "caller": saved.get("caller_identifier") or "Unknown caller",
            "summary": saved.get("call_summary") or transcript[:80],
            "action_items": list(saved.get("action_items") or []),
            "resolved": tool == "BlockSpam",
        })
        status.update(label=f"Call screened: {OUTCOMES.get(tool, {}).get('label', tool)}", state="complete", expanded=False)


# ---------- Sidebar: knowledge base and recent calls ----------

with st.sidebar:
    st.markdown("## ContextCall")
    st.caption("Answers your calls using what you already know, and only interrupts you when it matters.")

    st.markdown("### Knowledge base")
    st.caption(f"{len(pipeline.mock_database)} documents, {len(pipeline.chunks)} searchable chunks")
    for name in pipeline.mock_database:
        st.markdown(f"<div class='doc'>{html.escape(pretty_doc_name(name))}</div>", unsafe_allow_html=True)

    uploaded_files = st.file_uploader("Add documents", type=["txt", "pdf"], accept_multiple_files=True)
    for docs in uploaded_files or []:
        if docs.name not in pipeline.mock_database:
            text = extract_text(docs.name, docs.read())
            if text.strip():
                pipeline.add_document(docs.name, text)
                st.rerun()
            else:
                st.warning(f"No text found in {docs.name}. Scanned PDFs need OCR first.")



# ---------- Main area ----------

live_tab, log_tab, tools_tab = st.tabs(["Live call", "Call log", "Connected tools"])

with live_tab:
    left, right = st.columns([3, 2], gap="large")

    with left:
        st.markdown("### Incoming call")
        st.selectbox("Sample calls", list(SAMPLE_CALLS), key="sample", on_change=load_sample, label_visibility="collapsed")
        transcript = st.text_area(
            "What the caller said",
            key="transcript",
            height=140,
            placeholder="Paste or type a call transcript",
        )
        if st.button("Screen call", type="primary", disabled=not transcript.strip()):
            screen_call(transcript)

    with right:
        st.markdown("### Latest message")
        if st.session_state.calls:
            render_slip(st.session_state.calls[-1])
        else:
            st.caption("Screened calls show up here as a message slip.")

with log_tab:
    calls = st.session_state.calls
    if not calls:
        st.caption("The call log is empty. Every call you screen is kept here with its action items.")
    else:
        open_calls = [c for c in calls if not c["resolved"]]
        a, b, c = st.columns(3)
        a.metric("Calls screened", len(calls))
        b.metric("Waiting for you", len(open_calls))
        c.metric("Spam blocked", sum(1 for x in calls if x["tool"] == "BlockSpam"))

        view = st.radio("Show", ["Waiting for you", "All calls"], horizontal=True, label_visibility="collapsed")
        shown = open_calls if view == "Waiting for you" else calls

        for i, call in reversed(list(enumerate(calls))):
            if call not in shown:
                continue
            slip_col, action_col = st.columns([3, 1], gap="medium")
            with slip_col:
                render_slip(call, show_items=False)
            with action_col:
                for j, item in enumerate(call["action_items"]):
                    st.checkbox(item, key=f"item-{i}-{j}")
                if call["resolved"]:
                    if st.button("Reopen", key=f"reopen-{i}"):
                        call["resolved"] = False
                        st.rerun()
                else:
                    if st.button("Mark resolved", key=f"resolve-{i}", type="primary"):
                        call["resolved"] = True
                        st.rerun()
                with st.popover("Agent steps"):
                    for step in call["steps"] or ["Decided without searching the knowledge base."]:
                        st.write(step)

with tools_tab:
    st.markdown("### What the assistant can do")
    st.caption("Each tool is a function the AI can call during a call. The descriptions are the instructions it reads.")
    for model in [SearchKnowledgeBase, HandleAutonomously, EscalateToHuman, BlockSpam]:
        st.markdown(
            f"""<div class="tool-row"><span class="tool-name">{model.__name__}</span>
<span class="pill on">Active</span>
<div class="tool-desc">{html.escape(model.__doc__ or '')}</div></div>""",
            unsafe_allow_html=True,
        )

    st.markdown("### Not connected yet")
    for name, desc in [
        ("Calendar", "Check availability and book meetings, so calls like the dentist reminder can be handled without you."),
        ("Email", "Send follow-ups such as invoice reminders after a call."),
        ("Phone line", "Receive real calls and transcribe them live instead of pasting transcripts."),
    ]:
        st.markdown(
            f"""<div class="tool-row"><span class="tool-name">{name}</span>
<span class="pill off">Planned</span>
<div class="tool-desc">{desc}</div></div>""",
            unsafe_allow_html=True,
        )


# ---------- Sidebar: recent calls (drawn last so a call screened this run shows up) ----------

with st.sidebar:
    st.markdown("### Recent calls")
    if not st.session_state.calls:
        st.caption("No calls yet. Screen one in the Live call tab.")
    for call in reversed(st.session_state.calls):
        with st.expander(f"{call['time']}  {call['caller']}"):
            st.caption(OUTCOMES.get(call["tool"], {}).get("label", ""))
            st.write(call["summary"])
            st.markdown("**Transcript**")
            st.write(call["transcript"])

