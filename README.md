# repo-guide

repo-guide is a small AI agent that explores a GitHub repository and writes an onboarding guide for a new developer. It reads the code through the GitHub API, decides on its own which files to open, and returns the guide as JSON that is checked against a schema. Its claims about key files are checked against the files it actually read.

Status: work in progress.

## What it does

Give it a repo such as `pallets/flask` and it:

1. Calls Gemini with four tools it can use to look around the repo.
2. Runs a tool-calling loop of up to 10 steps, feeding each tool result back to the model.
3. Asks for the final answer as JSON matching a Pydantic schema (`RepoGuide`).
4. Repairs the JSON if it fails validation.
5. Runs a grounding check: any key file the model described without reading is fetched and re-verified, unsupported entries are dropped, and the `sources` list is replaced with the files the agent really read.

The guide contains the repo's purpose, tech stack, how to run it, key files with why each matters, an architecture summary and the sources it used.

## Files

| File | What's in it |
| --- | --- |
| `tools.py` | The four GitHub tools: `list_files`, `read_file` (200 numbered lines at a time), `search_code` and `get_repo_info`. Errors come back as plain messages the model can act on. |
| `agent.py` | The agent loop: system prompt, tool dispatch, a 10-step limit, a final no-tools call, and retries on rate limits (429) and server errors (5xx) with backoff. Also tracks which files were read. |
| `guide.py` | The `RepoGuide` schema, JSON parsing and repair, and the grounding check. |
| `hello.py` | A one-call test that the Gemini API key works. |

## How it works

```
question ──> Gemini ──> tool call? ──yes──> run tool (GitHub API) ──> result back to Gemini
                           │
                           no
                           ▼
                     JSON answer ──> validate (Pydantic) ──> grounding check ──> guide
```

The loop is written by hand rather than with the SDK's automatic function calling, so every step is printed and the step limit and error handling are under my control. The SDK builds each tool's description from its Python docstring.

## Setup

Requires Python 3.10 or newer.

```bash
git clone https://github.com/hauntedguest/repo-guide.git
cd repo-guide
python -m venv .venv
source .venv/bin/activate
pip install google-genai httpx python-dotenv pydantic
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

To try another repository, change the repo name at the bottom of `agent.py` or `guide.py`.

## Limits

- It reads code through the GitHub API, so it only works on repos the token can see.
- Ten tool steps is enough for a focused question but not for reading a whole large codebase.
- The free Gemini tier has per-minute limits. The agent waits and retries, so a run can pause for a minute.

## Tech

Python, Google Gemini API (`google-genai`) with function calling, Pydantic, httpx, GitHub REST API.
