"""Sync open repository stories into a user-owned GitHub Project via gh."""
import json
import subprocess
import sys

OWNER = "lmxx1234567"
REPO = "xiaomiauto_usb"
TITLE = "xiaomiauto_usb · Backup roadmap"


def gh(*args):
    return subprocess.check_output(["gh", *args], text=True).strip()


def sync(call=gh):
    if call("api", "user", "--jq", ".login") != OWNER:
        raise SystemExit(f"Sign in as {OWNER} before creating the project.")
    options = ("--owner", OWNER, "--format", "json")
    projects = json.loads(call("project", "list", *options, "--limit", "1000"))
    matches = [p for p in projects["projects"] if p["title"] == TITLE]
    if len(matches) > 1 or projects.get("totalCount", 0) > len(projects["projects"]):
        raise SystemExit("Resolve duplicate titles or incomplete project listing first.")
    project = matches[0] if matches else json.loads(
        call("project", "create", "--title", TITLE, *options))
    number = str(project["number"])
    call("project", "link", number, "--owner", OWNER, "--repo", REPO)
    items = json.loads(call("project", "item-list", number, *options, "--limit", "1000"))
    existing = {i.get("content", {}).get("url") for i in items["items"]}
    issues = json.loads(call("issue", "list", "--repo", f"{OWNER}/{REPO}",
                             "--limit", "1000", "--state", "open", "--json", "url"))
    for issue in issues:
        if issue["url"] not in existing:
            call("project", "item-add", number, "--owner", OWNER, "--url", issue["url"])
    return f"https://github.com/users/{OWNER}/projects/{number}"


if __name__ == "__main__":
    try:
        print(sync())
    except subprocess.CalledProcessError as error:
        sys.exit(error.returncode)
