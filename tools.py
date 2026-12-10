import os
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


def read_file(repo: str, path: str) -> str:
    """Read the text of one file in a GitHub repo."""
    url = f"{GITHUB_API}/repos/{repo}/contents/{path}"
    r = httpx.get(url, headers=HEADERS, timeout=15)
    if r.status_code != 200:
        return f"Error {r.status_code}: could not read '{path}'. Use list_files to see real paths."
    data = r.json()
    if isinstance(data, list):
        return f"'{path}' is a folder. Use list_files instead."
    text = base64.b64decode(data["content"]).decode("utf-8", errors="replace")
    if len(text) > MAX_CHARS:
        text = text[:MAX_CHARS] + "\n...[file cut off here]"
    return text


if __name__ == "__main__":
    print(list_files("pallets/flask"))
    print("-----")
    print(read_file("pallets/flask", "README.md")[:500])