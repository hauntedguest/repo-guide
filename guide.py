import re

from pydantic import BaseModel, Field
from agent import run_agent , call_model , final_config , types
from tools import read_file, read_ok, check_repo


class KeyFile(BaseModel):
    path: str = Field(description="Exact file path in the repo")
    why_it_matters: str


class RepoGuide(BaseModel):
    purpose: str = Field(description="What the project itself does and who it is for. Do not describe this guide.")
    tech_stack: list[str]
    how_to_run: list[str] = Field(description="Commands or steps, in order")
    key_files: list[KeyFile]
    architecture_summary: str
    sources: list[str] = Field(description="Every file path you actually read")

json_config = types.GenerateContentConfig(
    response_mime_type="application/json",
    response_schema=RepoGuide,   # Gemini must match this exact shape
)

GUIDE_TASK = "Explore this repo and write an onboarding guide for a new developer."


def parse_guide(text: str) -> RepoGuide:
    # models often wrap JSON in ```json fences, so strip them first
    text = text.strip().removeprefix("```json").removeprefix("```").removesuffix("```").strip()
    return RepoGuide.model_validate_json(text)

def check_grounding(guide: RepoGuide, read_paths: set[str]) -> list[str]:
    """Return key_files paths that the agent never actually read."""
    return [kf.path for kf in guide.key_files if kf.path not in read_paths]

def ground_guide(guide: RepoGuide, read_paths: set[str], repo: str) -> RepoGuide:
    unread = check_grounding(guide, read_paths)
    if unread:
        print(f"Described but never read: {unread}. Verifying...")
        fetched = {p: read_file(repo, p) for p in unread}
        found = {p: text for p, text in fetched.items() if read_ok(text)}
        if found:
            evidence = "\n\n".join(f"=== {p} ===\n{text}" for p, text in found.items())
            msg = (
                f"Here is your guide:\n{guide.model_dump_json()}\n\n"
                f"These key_files were described without being read. Their real content:\n{evidence}\n\n"
                "Rewrite why_it_matters for these files using ONLY this content. If a file is missing "
                "or does not support the claim, remove it from key_files. Reply with only the corrected JSON."
            )
            response = call_model([types.Content(role="user", parts=[types.Part(text=msg)])], cfg=json_config)
            guide = parse_guide(str(response.text))
            read_paths = read_paths | set(found)   # only files that really exist

    guide.key_files = [kf for kf in guide.key_files if kf.path in read_paths]  # code has the last word
    guide.sources = sorted(read_paths)   # ground truth, not the model's claim
    return guide

GITHUB_URL = re.compile(
    r"(?:(?:https?://)?(?:www\.)?github\.com/|git@github\.com:)"  # any GitHub prefix
    r"([^/?#\s]+)/([^/?#\s]+)",                                   # owner / name
    re.IGNORECASE,
)


def parse_repo(text: str) -> str:
    """Turn a GitHub URL or owner/name into plain owner/name."""
    text = text.strip()
    match = GITHUB_URL.match(text)
    repo = f"{match[1]}/{match[2]}" if match else text.strip("/")
    return repo.removesuffix(".git")

def write_guide(repo: str , on_step=None) -> RepoGuide:
    repo = parse_repo(repo)
    check_repo(repo)   # stop early, before any Gemini call
    answer, read_paths = run_agent(repo, GUIDE_TASK, on_step=on_step, schema=RepoGuide)
    guide = parse_guide(answer)
    return ground_guide(guide, read_paths, repo)

if __name__ == "__main__":
    guide = write_guide("pallets/flask")
    print(guide.model_dump_json(indent=2))