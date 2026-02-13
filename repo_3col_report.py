import re
import csv
import time
import requests


def build_headers(token: str | None = None) -> dict:
    # Token optional: public org test works without token
    headers = {
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }

    if token is not None and token.strip() != "":
        headers["Authorization"] = f"token {token}"

    return headers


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


def get_all_org_repos(org: str, token: str | None = None, per_page: int = 100) -> list[dict]:
    headers = build_headers(token)

    repos: list[dict] = []
    url = f"https://api.github.com/orgs/{org}/repos"
    params = {"per_page": per_page, "type": "all"}

    next_url = url
    while next_url is not None:
        response = requests.get(next_url, headers=headers, params=params, timeout=30)
        params = None  # next_url may already include query params

        if response.status_code >= 400:
            raise RuntimeError(f"GitHub API error {response.status_code}: {response.text}")

        data = response.json()
        if not isinstance(data, list):
            raise RuntimeError("Unexpected API response format.")

        repos.extend(data)
        next_url = parse_next_link(response.headers.get("Link"))

        time.sleep(0.2)

    return repos


def classify_repo(repo_name: str, topics: list[str]) -> str:
    # Very simple heuristic based on repo name + topics
    name = (repo_name or "").lower()
    topics_lower = [t.lower() for t in (topics or [])]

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

    return "OTHER"  # Instead of UNKNOWN


def category_to_type(category: str) -> str:
    if category == "UI":
        return "UI Repo"
    if category == "API":
        return "API Repo"
    if category == "BOTH":
        return "UI+API Repo"
    return "Other Repo"


def write_three_col_csv(output_csv: str, repos: list[dict]) -> None:
    with open(output_csv, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["repo_name", "repo_type", "repo_link"])

        for repo in repos:
            repo_name = repo.get("name", "")
            repo_link = repo.get("html_url", "")
            topics = repo.get("topics", []) or []

            category = classify_repo(repo_name, topics)
            repo_type = category_to_type(category)

            writer.writerow([repo_name, repo_type, repo_link])


if __name__ == "__main__":
    org_name = "github"   # matches https://github.com/orgs/github/repositories
    token = None          # keep None for public testing
    per_page = 100        # full run

    repos = get_all_org_repos(org=org_name, token=token, per_page=per_page)
    write_three_col_csv("repos_3col_other.csv", repos)

    print(f"Done. Total repos fetched: {len(repos)}")
    print("Created file: repos_3col_other.csv")
