# repo-guide

repo-guide is a small AI agent that explores a GitHub repository and writes an onboarding guide for a new developer. It reads the code through the GitHub API, decides on its own which files to open, and returns the guide as JSON that is checked against a schema. Its claims about key files are checked against the files it actually read. You can run it from the command line or through a small Streamlit web app.

Status: work in progress.

## What it does

Give it a repo such as `pallets/flask` (or a GitHub URL for it) and it:

1. Checks that the repo exists and the token can read it, before any Gemini call.
2. Calls Gemini with four tools it can use to look around the repo.
3. Runs a tool-calling loop of up to 10 steps, feeding each tool result back to the model.
4. Makes one last call that sees the whole exploration and must return JSON matching a Pydantic schema (`RepoGuide`), then validates it.
5. Runs a grounding check. Any key file the model described without reading is fetched. If the file exists, the model rewrites that entry from the real content. Entries for files the agent never read are dropped, and the `sources` list is replaced with the files the agent really read.

A file only counts as read when `read_file` returned its content, not an error message.

The guide contains the repo's purpose, tech stack, how to run it, key files with why each matters, an architecture summary and the sources it used.

## Files

| File | What's in it |
| --- | --- |
| `tools.py` | The four GitHub tools: `list_files`, `read_file` (200 numbered lines at a time), `search_code` and `get_repo_info`. Errors come back as plain messages the model can act on. Also `check_repo`, which stops early if the repo can't be read, and `read_ok`, which tells file content apart from an error message. |
| `agent.py` | The agent loop: system prompt, tool dispatch, a 10-step limit, a final no-tools call, and retries on rate limits (429) and server errors (5xx) with backoff. Also tracks which files were read. When given a schema, the final call returns JSON in that shape. An optional callback reports each tool step. |
| `guide.py` | The `RepoGuide` schema, repo name parsing (owner/name or a GitHub URL), JSON parsing and the grounding check. |
| `app.py` | The Streamlit web app. You enter a repo, see each tool call as it runs, and read the guide. Errors are shown as short readable messages. |
| `hello.py` | A one-call test that the Gemini API key works. |
| `requirements.txt` | Pinned versions of the dependencies. |

## How it works

```
question ──> Gemini ──> tool call? ──yes──> run tool (GitHub API) ──> result back to Gemini
                           │
                           no
                           ▼
             final JSON call (schema) ──> validate (Pydantic) ──> grounding check ──> guide
```

The loop is written by hand rather than with the SDK's automatic function calling, so every step is printed and the step limit and error handling are under my control. The SDK builds each tool's description from its Python docstring.

## Setup

Requires Python 3.10 or newer.

```bash
git clone https://github.com/hauntedguest/repo-guide.git
cd repo-guide
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Create a `.env` file in the project folder:

```
GEMINI_API_KEY=your-gemini-api-key
GITHUB_TOKEN=your-github-token
```

A GitHub token is needed because the code search API requires authentication, and it raises the rate limit for the other calls. A token with read access to public repositories is enough.

## Usage

Check that the Gemini key works:

```bash
python hello.py
```

Ask the agent a question about a repo (by default, how URL routing works in Flask):

```bash
python agent.py
```

Generate an onboarding guide (by default for `pallets/flask`):

```bash
python guide.py
```

To try another repository from the command line, change the repo name at the bottom of `agent.py` or `guide.py`.

Or run the web app and enter any repo as `owner/name` or a GitHub URL:

```bash
streamlit run app.py
```

## Limits

- It reads code through the GitHub API, so it only works on repos the token can see.
- Ten tool steps is enough for a focused question but not for reading a whole large codebase.
- The free Gemini tier has per-minute limits. The agent waits and retries, so a run can pause for a minute.
- If the final JSON fails validation, the run stops with an error. There is no repair step for it.

## Tech

Python, Google Gemini API (`google-genai`) with function calling, Pydantic, httpx, Streamlit, GitHub REST API.
