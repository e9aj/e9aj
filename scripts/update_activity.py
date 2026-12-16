"""Render a public-only GitHub activity panel with the Python standard library."""

from __future__ import annotations

import html
import json
import os
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from datetime import datetime, timezone

OWNER = "e9aj"
BASE = "https://api.github.com"
OUTPUT = Path(__file__).resolve().parents[1] / "assets" / "activity.svg"
EVENT_LABELS = {
    "PushEvent": "Code pushed",
    "PullRequestEvent": "Pull request activity",
    "ReleaseEvent": "Release activity",
    "CreateEvent": "Repository or branch created",
}


def fetch(path: str) -> object:
    token = os.environ.get("GH_TOKEN", "")
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "e9aj-public-profile-generator",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"
    request = Request(BASE + path, headers=headers)
    try:
        with urlopen(request, timeout=15) as response:
            return json.load(response)
    except (HTTPError, URLError, TimeoutError, json.JSONDecodeError) as error:
        raise RuntimeError(f"GitHub public API request failed for {path}: {type(error).__name__}") from error


def xml(value: object) -> str:
    return html.escape(str(value), quote=True)


def text(x: int, y: int, value: object, kind: str = "small") -> str:
    return f'<text x="{x}" y="{y}" class="{kind}">{xml(value)}</text>'


def render() -> str:
    user = fetch(f"/users/{OWNER}")
    repos = fetch(f"/users/{OWNER}/repos?per_page=100&type=owner&sort=pushed")
    events = fetch(f"/users/{OWNER}/events/public?per_page=100")
    if not isinstance(user, dict) or not isinstance(repos, list) or not isinstance(events, list):
        raise RuntimeError("Unexpected GitHub API response shape")
    if user.get("login", "").lower() != OWNER:
        raise RuntimeError("GitHub owner mismatch")

    originals = [
        repo for repo in repos
        if isinstance(repo, dict)
        and repo.get("private") is False
        and repo.get("fork") is False
        and isinstance(repo.get("owner"), dict)
        and repo["owner"].get("login", "").lower() == OWNER
    ]
    languages: dict[str, int] = {}
    for repo in originals[:20]:
        counts = fetch(f"/repos/{OWNER}/{repo['name']}/languages")
        if not isinstance(counts, dict):
            raise RuntimeError("Unexpected languages response shape")
        for language, size in counts.items():
            if isinstance(language, str) and isinstance(size, int) and size > 0:
                languages[language] = languages.get(language, 0) + size

    recent = []
    seen_dates = set()
    for event in events:
        if not isinstance(event, dict) or event.get("type") not in EVENT_LABELS:
            continue
        repo_name = event.get("repo", {}).get("name", "")
        if not isinstance(repo_name, str) or not repo_name.startswith(OWNER + "/"):
            continue
        date = str(event.get("created_at", ""))[:10]
        if len(date) == 10 and date not in seen_dates:
            recent.append((date, EVENT_LABELS[event["type"]], repo_name.split("/", 1)[1]))
            seen_dates.add(date)
        if len(recent) == 3:
            break

    now = datetime.now(timezone.utc).strftime("%d %b %Y · %H:%M UTC")
    count = user.get("public_repos")
    count_label = str(count) if isinstance(count, int) else "—"
    parts = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="480" height="460" viewBox="0 0 480 460" role="img" aria-labelledby="title desc">',
        '<title id="title">E9AJ public GitHub activity</title><desc id="desc">Public repository languages and recent public events, generated from GitHub API data.</desc>',
        '<style>.head{font:700 24px Arial,Helvetica,sans-serif;fill:#f7f7f5}.small{font:500 18px Consolas,monospace;fill:#b8bec4}.label{font:600 18px Consolas,monospace;fill:#f7f7f5}.meta{font:500 15px Consolas,monospace;fill:#aab2b9}</style>',
        '<rect width="480" height="460" fill="#0b0d10"/><rect x="1" y="1" width="478" height="458" fill="none" stroke="#56606a"/>',
        '<path d="M1 88H479M1 308H479" stroke="#3b434b"/>',
        text(24, 38, "E9AJ / PUBLIC DEVELOPMENT", "head"),
        text(24, 67, f"UPDATED {now}", "meta"),
        text(24, 124, f"{count_label} PUBLIC {'REPOSITORY' if count == 1 else 'REPOSITORIES'}", "label"),
        text(24, 338, "RECENT PUBLIC EVENTS", "label"),
    ]

    total = sum(languages.values())
    ranked = sorted(languages.items(), key=lambda item: (-item[1], item[0]))[:5]
    if total:
        cursor = 24
        shades = ["#f7f7f5", "#bfc6cc", "#89939c", "#626b74", "#414a52"]
        for index, (language, size) in enumerate(ranked):
            width = round(432 * size / total)
            if index == len(ranked) - 1:
                width = min(width, 456 - cursor)
            parts.append(f'<rect x="{cursor}" y="145" width="{max(width, 2)}" height="22" fill="{shades[index]}"/>')
            cursor += width
        for index, (language, size) in enumerate(ranked):
            percentage = 100 * size / total
            formatted = f"{percentage:.1f}%" if percentage < 1 else f"{percentage:.0f}%"
            parts.append(text(24, 197 + index * 23, f"{language}  {formatted}", "small"))
    else:
        parts.append(text(24, 190, "No public language data returned", "small"))

    if recent:
        for index, (date, label, repo_name) in enumerate(recent):
            parts.append(text(24, 369 + index * 25, f"{date}  {label} · {repo_name[:18]}", "meta"))
    else:
        parts.append(text(24, 378, "No recent public events returned", "small"))
    parts.append(text(24, 442, "SOURCE / GITHUB PUBLIC API", "meta"))
    parts.append('</svg>')
    return "\n".join(parts) + "\n"


def main() -> None:
    output = render()
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(output, encoding="utf-8")
    print(f"Wrote {OUTPUT.name} from public GitHub data")


if __name__ == "__main__":
    main()
