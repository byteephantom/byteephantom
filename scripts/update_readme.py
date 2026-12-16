"""Auto-update README.md sections using the GitHub API.

Sections are replaced between markers like <!--REPOS:START--> ... <!--REPOS:END-->.
No third-party packages needed.
"""
import json
import os
import re
import urllib.request
from datetime import datetime, timezone

USER = os.environ.get("GH_USER", "byteephantom")
TOKEN = os.environ.get("GITHUB_TOKEN")
README = "README.md"
LATEST_COUNT = 6
ACTIVITY_COUNT = 8


def api(url):
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "readme-updater",
    }
    if TOKEN:
        headers["Authorization"] = f"Bearer {TOKEN}"
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def parse(ts):
    return datetime.fromisoformat(ts.replace("Z", "+00:00"))


def ago(ts):
    delta = datetime.now(timezone.utc) - parse(ts)
    s = int(delta.total_seconds())
    if s < 3600:
        return f"{max(s // 60, 1)}m ago"
    if s < 86400:
        return f"{s // 3600}h ago"
    if s < 86400 * 30:
        return f"{s // 86400}d ago"
    if s < 86400 * 365:
        return f"{s // (86400 * 30)}mo ago"
    return f"{s // (86400 * 365)}y ago"


def replace_block(text, name, content):
    pattern = re.compile(
        rf"(<!--{name}:START-->)(.*?)(<!--{name}:END-->)", re.DOTALL
    )
    return pattern.sub(lambda m: f"{m.group(1)}\n{content}\n{m.group(3)}", text)


def clean(desc):
    return (desc or "No description yet").replace("|", "/").replace("\n", " ")


def get_repos():
    repos = api(
        f"https://api.github.com/users/{USER}/repos?per_page=100&type=owner&sort=pushed"
    )
    repos = [r for r in repos if not r["fork"] and r["name"].lower() != USER.lower()]
    repos.sort(key=lambda r: r["pushed_at"], reverse=True)
    return repos


def build_latest(repos):
    rows = ["| Project | About | Language | ⭐ | Updated |", "|---|---|---|---|---|"]
    for r in repos[:LATEST_COUNT]:
        rows.append(
            f"| [**{r['name']}**]({r['html_url']}) | {clean(r['description'])} | "
            f"{r['language'] or '-'} | {r['stargazers_count']} | {ago(r['pushed_at'])} |"
        )
    return "\n".join(rows)


def build_all(repos):
    rows = ["| Repository | Language | ⭐ | Last push |", "|---|---|---|---|"]
    for r in repos:
        rows.append(
            f"| [{r['name']}]({r['html_url']}) | {r['language'] or '-'} | "
            f"{r['stargazers_count']} | {ago(r['pushed_at'])} |"
        )
    return "\n".join(rows)


def build_stats(repos):
    stars = sum(r["stargazers_count"] for r in repos)
    now = datetime.now(timezone.utc).strftime("%d %b %Y, %H:%M UTC")
    return (
        f"<div align=\"center\">\n\n"
        f"![Repos](https://img.shields.io/badge/Public_Repos-{len(repos)}-2ea44f?style=for-the-badge)\n"
        f"![Stars](https://img.shields.io/badge/Stars_Earned-{stars}-f1c40f?style=for-the-badge)\n"
        f"![Updated](https://img.shields.io/badge/Auto--updated-{now.replace(' ', '_').replace('-', '--')}-0e75b6?style=for-the-badge)\n\n"
        f"</div>"
    )


def build_activity():
    events = api(f"https://api.github.com/users/{USER}/events/public?per_page=100")
    lines = []
    for e in events:
        repo = e["repo"]["name"]
        url = f"https://github.com/{repo}"
        t = e["type"]
        p = e.get("payload", {})
        if t == "PushEvent":
            n = p.get("size") or len(p.get("commits", [])) or 1
            msg = f"🔨 Pushed {n} commit{'s' if n != 1 else ''} to [{repo}]({url})"
        elif t == "CreateEvent" and p.get("ref_type") == "repository":
            msg = f"🆕 Created repository [{repo}]({url})"
        elif t == "WatchEvent":
            msg = f"⭐ Starred [{repo}]({url})"
        elif t == "PullRequestEvent":
            msg = f"🔀 {p.get('action', 'updated').capitalize()} a pull request in [{repo}]({url})"
        elif t == "IssuesEvent":
            msg = f"🐛 {p.get('action', 'updated').capitalize()} an issue in [{repo}]({url})"
        elif t == "ForkEvent":
            msg = f"🍴 Forked [{repo}]({url})"
        else:
            continue
        lines.append(f"- {msg} · _{ago(e['created_at'])}_")
        if len(lines) >= ACTIVITY_COUNT:
            break
    return "\n".join(lines) or "- No recent public activity"


def gql(query, variables):
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": query, "variables": variables}).encode(),
        headers={
            "Authorization": f"Bearer {TOKEN}",
            "User-Agent": "readme-updater",
            "Content-Type": "application/json",
        },
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def build_contrib():
    q = """
    query($login: String!) {
      user(login: $login) {
        contributionsCollection {
          totalCommitContributions
          contributionCalendar {
            totalContributions
            weeks { contributionDays { date contributionCount } }
          }
        }
      }
    }"""
    data = gql(q, {"login": USER})["data"]["user"]["contributionsCollection"]
    cal = data["contributionCalendar"]
    days = [d for w in cal["weeks"] for d in w["contributionDays"]]
    days.sort(key=lambda d: d["date"])
    today = datetime.now(timezone.utc).date().isoformat()
    days = [d for d in days if d["date"] <= today]

    longest = run = 0
    for d in days:
        run = run + 1 if d["contributionCount"] > 0 else 0
        longest = max(longest, run)

    current = 0
    for i, d in enumerate(reversed(days)):
        if d["contributionCount"] > 0:
            current += 1
        elif i == 0:  # aaj abhi tak 0 ho to streak mat todo
            continue
        else:
            break

    return (
        "<div align=\"center\">\n\n"
        f"![Contributions](https://img.shields.io/badge/Contributions_(last_year)-{cal['totalContributions']}-2ea44f?style=for-the-badge&logo=github)\n"
        f"![Commits](https://img.shields.io/badge/Commits-{data['totalCommitContributions']}-0e75b6?style=for-the-badge)\n"
        f"![Current Streak](https://img.shields.io/badge/Current_Streak-{current}_days-ff6b35?style=for-the-badge)\n"
        f"![Longest Streak](https://img.shields.io/badge/Longest_Streak-{longest}_days-8957e5?style=for-the-badge)\n\n"
        "</div>"
    )


def main():
    with open(README, encoding="utf-8") as f:
        text = f.read()

    repos = get_repos()
    text = replace_block(text, "STATS", build_stats(repos))
    text = replace_block(text, "REPOS", build_latest(repos))
    text = replace_block(text, "ALLREPOS", build_all(repos))
    text = replace_block(text, "ACTIVITY", build_activity())
    text = replace_block(text, "CONTRIB", build_contrib())

    with open(README, "w", encoding="utf-8") as f:
        f.write(text)
    print(f"Updated README with {len(repos)} repos")


if __name__ == "__main__":
    main()
