import os
import re
import csv
import time
import requests


# ----------------------------
# 1) Get value from environment variable
# ----------------------------
def _get_env_value(key_name: str) -> str:
    """
    Gets a value from environment variables.

    Why:
      - We do not store the token inside the code.
      - This keeps the code secure.

    Returns:
      - The value as a string.
    """
    value = os.getenv(key_name)

    if value is None:
        raise ValueError(f"Environment variable '{key_name}' not found.")

    value = value.strip()

    if value == "":
        raise ValueError(f"Environment variable '{key_name}' is empty.")

    return value


# ----------------------------
# 2) Create headers for GitHub API
# ----------------------------
def _build_headers(token: str) -> dict:
    """
    Creates headers for GitHub API requests.

    We need:
      - Authorization (token)
      - Accept header (JSON format)
    """
    return {
        "Authorization": f"token {token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }


# ----------------------------
# 3) Find next page link (for pagination)
# ----------------------------
def _parse_next_link(link_header: str | None) -> str | None:
    """
    GitHub returns data in pages.
    This function checks if there is a "next page".

    If next page exists → return its URL
    If not → return None
    """
    if link_header is None:
        return None

    parts = link_header.split(",")

    for part in parts:
        section = part.strip()

        if 'rel="next"' in section:
            start_index = section.find("<") + 1
            end_index = section.find(">")
            return section[start_index:end_index]

    return None


# ----------------------------
# 4) Get all repos from the organization
# ----------------------------
def _get_all_org_repos(org: str, headers: dict) -> list[dict]:
    """
    Gets ALL repositories from a GitHub organization.

    Steps:
      1) Call GitHub API
      2) Save repos from current page
      3) Check if next page exists
      4) Repeat until done
    """
    repos = []

    url = f"https://api.github.com/orgs/{org}/repos"
    params = {"per_page": 100, "type": "all"}

    next_url = url

    while next_url is not None:
        response = requests.get(next_url, headers=headers, params=params, timeout=30)

        params = None  # Avoid duplicate query parameters

        if response.status_code >= 400:
            raise RuntimeError(f"GitHub API error {response.status_code}: {response.text}")

        data = response.json()

        if not isinstance(data, list):
            raise RuntimeError("Unexpected API response format.")

        repos.extend(data)

        next_url = _parse_next_link(response.headers.get("Link"))

        time.sleep(0.2)

    return repos


# ----------------------------
# 5) Detect if repo is UI or API
# ----------------------------
def _classify_repo(repo_name: str, topics: list[str]) -> str:
    """
    Decides if a repo is:
      - UI (frontend)
      - API (backend)
      - BOTH
      - UNKNOWN

    First checks topics.
    If no topics match, checks repo name.
    """
    name = repo_name.lower()
    topics_lower = [t.lower() for t in topics]

    ui_words = {"ui", "frontend", "web", "client"}
    api_words = {"api", "backend", "service", "microservice"}

    ui_topic = any(t in ui_words for t in topics_lower)
    api_topic = any(t in api_words for t in topics_lower)

    ui_name = (
        re.search(r"(^ui[-_])|([-_]ui$)", name) is not None
        or "frontend" in name
        or "web" in name
        or "portal" in name
        or "client" in name
    )

    api_name = (
        re.search(r"(^api[-_])|([-_]api$)", name) is not None
        or "backend" in name
        or "service" in name
        or "microservice" in name
    )

    if ui_topic and not api_topic:
        return "UI"

    if api_topic and not ui_topic:
        return "API"

    if ui_name and not api_name:
        return "UI"

    if api_name and not ui_name:
        return "API"

    if (ui_topic and api_topic) or (ui_name and api_name):
        return "BOTH"

    return "UNKNOWN"


# ----------------------------
# 6) Create simple report row
# ----------------------------
def _extract_repo_row(repo: dict) -> dict:
    """
    Creates a smaller dictionary from the full repo data.
    This makes CSV export easier.
    """
    topics = repo.get("topics", []) or []

    return {
        "name": repo.get("name", ""),
        "full_name": repo.get("full_name", ""),
        "category": _classify_repo(repo.get("name", ""), topics),
        "private": repo.get("private", True),
        "archived": repo.get("archived", False),
        "language": repo.get("language", ""),
        "updated_at": repo.get("updated_at", ""),
        "default_branch": repo.get("default_branch", ""),
        "html_url": repo.get("html_url", ""),
        "topics": ",".join(topics),
    }


# ----------------------------
# 7) Save data to CSV file
# ----------------------------
def _write_csv(file_path: str, rows: list[dict]) -> None:
    """
    Saves rows into a CSV file.
    """
    if not rows:
        return

    fieldnames = list(rows[0].keys())

    with open(file_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()

        for row in rows:
            writer.writerow(row)


# =========================================================
# MAIN FUNCTION (READ ONLY)
# =========================================================
def collect_repo_info_read_only(
    org: str | None = None,
    token: str | None = None,
    csv_prefix: str = "repos",
    export_csv: bool = True
) -> dict:
    """
    Main function:

      - Reads all repos
      - Classifies them
      - Exports CSV files (optional)

    IMPORTANT:
      - This does NOT change anything in GitHub.
      - It only reads data.
    """

    if token is None:
        token = _get_env_value("GITHUB_TOKEN")

    if org is None:
        org = _get_env_value("GITHUB_ORG")

    headers = _build_headers(token)
    repos = _get_all_org_repos(org, headers)

    all_rows = [_extract_repo_row(repo) for repo in repos]

    ui_rows = [r for r in all_rows if r["category"] == "UI"]
    api_rows = [r for r in all_rows if r["category"] == "API"]
    both_rows = [r for r in all_rows if r["category"] == "BOTH"]
    unknown_rows = [r for r in all_rows if r["category"] == "UNKNOWN"]

    created_files = []

    if export_csv:
        files = {
            "all": all_rows,
            "ui": ui_rows,
            "api": api_rows,
            "both": both_rows,
            "unknown": unknown_rows,
        }

        for key, rows in files.items():
            filename = f"{csv_prefix}_{key}.csv"
            _write_csv(filename, rows)
            created_files.append(filename)

    return {
        "org": org,
        "total": len(all_rows),
        "ui_count": len(ui_rows),
        "api_count": len(api_rows),
        "both_count": len(both_rows),
        "unknown_count": len(unknown_rows),
        "files_created": created_files,
    }


if __name__ == "__main__":
    summary = collect_repo_info_read_only(csv_prefix="team250")
    print(summary)
