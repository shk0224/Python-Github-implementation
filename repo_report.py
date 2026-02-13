import re
import csv
import time
import requests


# ----------------------------
# Build GitHub API headers (token is OPTIONAL)
# - If token is provided, we add Authorization header
# - If token is not provided, we do public read-only calls
# ----------------------------
def build_headers(token: str | None = None) -> dict:
    headers = {
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }

    if token is not None and token.strip() != "":
        headers["Authorization"] = f"token {token}"

    return headers


# ----------------------------
# Parse next page URL from GitHub pagination header
# ----------------------------
def parse_next_link(link_header: str | None) -> str | None:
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
# Fetch all repos from a GitHub org (read-only)
# per_page=10 is fast (quick test)
# per_page=100 is full run (more repos, slower)
# ----------------------------
def get_all_org_repos(org: str, token: str | None = None, per_page: int = 10) -> list[dict]:
    headers = build_headers(token)

    repos = []
    url = f"https://api.github.com/orgs/{org}/repos"
    params = {"per_page": per_page, "type": "all"}

    next_url = url

    while next_url is not None:
        response = requests.get(next_url, headers=headers, params=params, timeout=30)
        params = None  # avoid duplicate query params on next_url

        if response.status_code >= 400:
            raise RuntimeError(f"GitHub API error {response.status_code}: {response.text}")

        data = response.json()
        if not isinstance(data, list):
            raise RuntimeError("Unexpected API response format.")

        repos.extend(data)
        next_url = parse_next_link(response.headers.get("Link"))

        time.sleep(0.2)

    return repos


# ----------------------------
# Classify repo (simple heuristic)
# ----------------------------
def classify_repo(repo_name: str, topics: list[str]) -> str:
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
# Build a CSV-friendly row
# ----------------------------
def extract_repo_row(repo: dict) -> dict:
    topics = repo.get("topics", []) or []

    return {
        "name": repo.get("name", ""),
        "full_name": repo.get("full_name", ""),
        "category": classify_repo(repo.get("name", ""), topics),
        "private": repo.get("private", True),
        "archived": repo.get("archived", False),
        "language": repo.get("language", ""),
        "updated_at": repo.get("updated_at", ""),
        "default_branch": repo.get("default_branch", ""),
        "html_url": repo.get("html_url", ""),
        "topics": ",".join(topics),
    }


# ----------------------------
# Write CSV file
# ----------------------------
def write_csv(file_path: str, rows: list[dict]) -> None:
    if not rows:
        return

    fieldnames = list(rows[0].keys())

    with open(file_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow(row)


# =========================================================
# MAIN (READ ONLY)
# - Tests on https://github.com/orgs/github/repositories
# - Org name is "github"
# =========================================================
def collect_repo_info_read_only(
    org: str = "github",
    token: str | None = None,
    csv_prefix: str = "team250",
    export_csv: bool = True,
    per_page: int = 10
) -> dict:
    repos = get_all_org_repos(org=org, token=token, per_page=per_page)
    all_rows = [extract_repo_row(r) for r in repos]

    ui_rows = [r for r in all_rows if r["category"] == "UI"]
    api_rows = [r for r in all_rows if r["category"] == "API"]
    both_rows = [r for r in all_rows if r["category"] == "BOTH"]
    unknown_rows = [r for r in all_rows if r["category"] == "UNKNOWN"]

    created_files = []

    if export_csv:
        file_map = {
            "all": all_rows,
            "ui": ui_rows,
            "api": api_rows,
            "both": both_rows,
            "unknown": unknown_rows,
        }

        for key, rows in file_map.items():
            filename = f"{csv_prefix}_{key}.csv"
            write_csv(filename, rows)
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
    # Quick test (fast)
    summary = collect_repo_info_read_only(org="github", token=None, csv_prefix="team250", export_csv=True, per_page=10)
    print(summary)

    # Full run (slower / more repos)
    # summary_full = collect_repo_info_read_only(org="github", token=None, csv_prefix="team250_full", export_csv=True, per_page=100)
    # print(summary_full)
