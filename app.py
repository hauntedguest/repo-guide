import logging

import httpx
import streamlit as st
from google.genai import errors
from pydantic import ValidationError

from guide import write_guide, parse_repo
from tools import RepoError


def friendly_error(e: Exception) -> str:
    if isinstance(e, RepoError):
        return str(e)
    if isinstance(e, ValidationError):
        return "Gemini returned an answer in the wrong format. Please try again."
    if isinstance(e, errors.ClientError):
        return f"Gemini rejected the request ({e.code}). Check your API key and model name."
    if isinstance(e, httpx.HTTPError):
        return "Network problem while contacting GitHub or Gemini. Check your connection."
    if isinstance(e, RuntimeError):
        return "Gemini is busy or you've hit your rate limit. Wait a few minutes and try again."
    return f"Unexpected error ({type(e).__name__}). See the terminal for details."


st.set_page_config(page_title="Repo Guide", page_icon="🧭")
st.title("🧭 Repo Guide")
st.caption("An AI agent that explores a GitHub repo and writes an onboarding guide.")

repo = parse_repo(st.text_input("GitHub repo (owner/name)", placeholder="pallets/flask"))

if st.button("Generate guide", disabled=not repo):
    st.session_state.pop("result", None)   # clear the old guide first
    error = None
    with st.status("Agent is exploring the repo...", expanded=True) as status:
        st.caption("Usually 1-2 minutes, longer if Gemini is busy or rate limited.")
        def show_step(name, args, result):
            st.write(f"🔧 `{name}` {dict(args)}")
        try:
            guide = write_guide(repo, on_step=show_step)
            status.update(label="Guide ready", state="complete", expanded=False)
        except Exception as e:
            logging.exception("Guide generation failed")  # full traceback in your terminal
            status.update(label="Could not generate the guide", state="error")
            error = friendly_error(e)
    if error:
        st.error(error)
        st.stop()

    st.session_state.result = (repo, guide)

# draw from the stored copy, so the guide survives reruns
if "result" in st.session_state:
    shown_repo, guide = st.session_state.result
    st.subheader("Purpose")
    st.write(guide.purpose)
    st.subheader("Tech stack")
    st.write(", ".join(guide.tech_stack))
    st.subheader("How to run")
    for cmd in guide.how_to_run:
        st.code(cmd)
    st.subheader("Key files")
    for kf in guide.key_files:
        st.markdown(f"**[`{kf.path}`](https://github.com/{shown_repo}/blob/HEAD/{kf.path})**: {kf.why_it_matters}")
    st.subheader("Architecture")
    st.write(guide.architecture_summary)
    st.caption("Files the agent actually read: " + ", ".join(f"`{p}`" for p in guide.sources))
