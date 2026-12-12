import os
import re
import base64
import httpx
from dotenv import load_dotenv

load_dotenv()
GITHUB_API = "https://api.github.com"
HEADERS = {
    "Authorization": f"Bearer {os.environ['GITHUB_TOKEN']}",
    "Accept": "application/vnd.github+json",
}
MAX_CHARS = 8000  # stop huge files from flooding the model


class RepoError(Exception):
    """The repo can't be read. The message is shown to the user."""


def check_repo(repo: str) -> None:
    """Raise RepoError unless the repo exists and our token can read it."""
    if not re.fullmatch(r"[\w.-]+/[\w.-]+", repo):
        raise RepoError("Enter the repo as owner/name, for example pallets/flask.")
    r = httpx.get(f"{GITHUB_API}/repos/{repo}", headers=HEADERS, timeout=15)
    if r.status_code == 404:
        raise RepoError(f"Repo '{repo}' was not found. Check the spelling, or whether your token can see it.")
    if r.status_code != 200:
        raise RepoError(f"GitHub returned {r.status_code}. Check GITHUB_TOKEN, or wait if you've hit GitHub's rate limit.")


def list_files(repo: str, path: str = "") -> str:
    """List files and folders at a path in a GitHub repo, e.g. repo='pallets/flask'."""
    url = f"{GITHUB_API}/repos/{repo}/contents/{path}"
    r = httpx.get(url, headers=HEADERS, timeout=15)
    if r.status_code != 200:
        return f"Error {r.status_code}: could not list '{path}'. Check that the path exists."
    items = r.json()
    if isinstance(items, dict):
        return f"'{path}' is a file, not a folder. Use read_file instead."
    lines = [("[dir] " if i["type"] == "dir" else "") + i["path"] for i in items]
    return "\n".join(lines)


def read_file(repo: str, path: str , start_line: int = 1) -> str:
    """Read one file in a GitHub repo, 200 numbered lines at a time. Use start_line to read further, e.g. start_line=201."""
    start_line = max(1, int(start_line))  # the model may send 0, -5, "201" or 201.0
    url = f"{GITHUB_API}/repos/{repo}/contents/{path}"
    r = httpx.get(url, headers=HEADERS, timeout=15)
    if r.status_code != 200:
        return f"Error {r.status_code}: could not read '{path}'. Use list_files to see real paths."
    data = r.json()
    if isinstance(data, list):
        return f"'{path}' is a folder. Use list_files instead."
    text = base64.b64decode(data["content"]).decode("utf-8", errors="replace")
    lines=text.splitlines()
    chunk = lines[start_line - 1 : start_line - 1 + 200]
    chunk = [f"{n}: {line}" for n, line in enumerate(chunk, start=start_line)]
    #If more lines remain, end with f"...[file continues, call read_file with start_line={start_line + 200}]"
    if len(lines) > start_line - 1 + 200:
        chunk.append(f"...[file continues, call read_file with start_line={start_line + 200}]")
    if not chunk:
        return f"'{path}' has only {len(lines)} lines. Use a start_line of {len(lines)} or less."
    text = "\n".join(chunk)
    return text

def read_ok(result: str) -> bool:
    """True only if read_file returned file content (numbered lines), not a message."""
    return result[:1].isdigit()


def search_code(repo: str, query: str) -> str:
    """Search for a word or phrase inside the code of a GitHub repo. Returns paths of matching files."""
    r = httpx.get(
        f"{GITHUB_API}/search/code",
        headers=HEADERS,
        params={"q": f"{query} repo:{repo}", "per_page": 10},
        timeout=15,
    )
    if r.status_code != 200:
        return f"Error {r.status_code}: code search failed. Try a simpler word, or use list_files."
    items = r.json().get("items", [])
    if not items:
        return f"No files in {repo} contain '{query}'. Try a different word."
    return "\n".join(item["path"] for item in items) # print first 200 chars of each item content to avoid flooding the model

def get_repo_info(repo : str) -> str:
    """Get basic info about a GitHub repo."""
    r = httpx.get(f"{GITHUB_API}/repos/{repo}", headers=HEADERS, timeout=15)
    if r.status_code != 200:
        return f"Error {r.status_code}: could not get info for '{repo}'. Check that the repo exists."
    data = r.json()
    info = {
        "name": data.get("full_name"),
        "description": data.get("description"),
        "stars": data.get("stargazers_count"),
        "forks": data.get("forks_count"),
        "open_issues": data.get("open_issues_count"),
        "default_branch": data.get("default_branch"),
        "languages":  data.get("language") or "unknown",
    }
    return "\n".join(f"{k}: {v}" for k, v in info.items())

if __name__ == "__main__":
    print(list_files("pallets/flask"))
    print("-----")
    print(read_file("pallets/flask", "README.md")[:500])
    print("-----")
    print(search_code("pallets/flask", "app"))
    print("-----")
    print(get_repo_info("pallets/flask"))