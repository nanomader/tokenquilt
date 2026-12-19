"""Publish one generated file using the signed in GitHub CLI."""

import base64
import json
import os
import re
import subprocess
from pathlib import Path

from tokenquilt.card import MARKER


def github(path, body=None, optional=False):
    args = ["gh", "api", "--hostname", "github.com", path]
    if body is not None:
        args += ["--method", "PUT", "--input", "-"]
    result = subprocess.run(
        args,
        input=json.dumps(body) if body else None,
        capture_output=True,
        check=False,
        text=True,
        timeout=40,
        cwd=Path.home(),
        env=dict(os.environ, GH_PROMPT_DISABLED="1"),
    )
    if result.returncode:
        if optional and "HTTP 404" in result.stderr:
            return None
        status = re.search(r"HTTP \d{3}", result.stderr)
        code = status[0] if status else "request failed"
        raise ValueError(f"GitHub {code} at {path}. Check gh auth status and profile repository access.")
    return json.loads(result.stdout)


def validate_owner(owner):
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9-]{0,38}", owner):
        raise ValueError("Use your GitHub login, for example octocat.")


def publish(owner, svg, *, dry_run=False):
    validate_owner(owner)
    user = github("user")
    if user["login"].lower() != owner.lower():
        raise ValueError("GitHub account changed. Switch back with gh auth switch.")
    repo = f"repos/{owner}/{owner}"
    info = github(repo)
    public = not info["private"] and info.get("visibility", "public") == "public"
    if not public or info["full_name"].lower() != f"{owner}/{owner}".lower():
        raise ValueError("Expected a public GitHub profile repository matching your login.")
    path = repo + "/contents/tokenquilt.svg"
    old = github(path, optional=True)
    url = f"https://github.com/{owner}/{owner}/blob/{info['default_branch']}/tokenquilt.svg"
    committer = {"name": owner, "email": f"{user['id']}+{owner}@users.noreply.github.com"}
    author = {"name": "TokenQuilt", "email": "sync@tokenquilt.invalid"}
    body = {
        "message": "Update TokenQuilt activity",
        "author": author,
        "committer": committer,
        "content": base64.b64encode(svg.encode()).decode(),
    }
    if old is not None:
        if (
            not isinstance(old, dict)
            or old.get("type") != "file"
            or not old.get("content")
            or old.get("symlink_target")
        ):
            raise ValueError("Another tokenquilt.svg exists. Move it before publishing.")
        previous = base64.b64decode(old["content"]).decode()
        if previous == svg:
            return {"change": "unchanged", "url": url}
        if MARKER not in previous:
            raise ValueError("Another tokenquilt.svg exists. Move it before publishing.")
        body["sha"] = old["sha"]
    if not dry_run:
        github(path, body)
    return {"change": "create" if old is None else "update", "url": url}
