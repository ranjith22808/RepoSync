import re
import subprocess
from pathlib import Path

GITHUB_URL_RE = re.compile(r"github\.com[:/](.+?)(?:\.git)/?$")

MISSING = "missing"
ONDISK = "ondisk"
CLONED = "cloned"
UPDATED = "updated"
ERROR = "error"


def run(cmd, cwd=None):
    proc = subprocess.run(
        cmd,
        cwd=cwd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    return proc.returncode == 0, (proc.stdout or "") + (proc.stderr or "")


def gh_authenticated():
    return run(["gh", "auth", "status"])[0]


def list_repos(owner=None, org=None, include_forks=False):
    cmd = ["gh", "repo", "list"]
    if org:
        cmd += ["--org", org]
    elif owner:
        cmd.append(owner)
    cmd += [
        "--limit", "1000",
        "--json", "nameWithOwner,isFork",
        "--jq", r'.[] | "\(.nameWithOwner) \(.isFork)"',
    ]
    ok, output = run(cmd)
    if not ok:
        raise RuntimeError(output.strip())
    repos = set()
    for line in output.splitlines():
        parts = line.rsplit(" ", 1)
        if len(parts) != 2:
            continue
        name, fork = parts[0], parts[1] == "true"
        if fork and not include_forks:
            continue
        repos.add(name)
    return sorted(repos)


_auth_user_cache = None


def authenticated_user():
    global _auth_user_cache
    if _auth_user_cache is None:
        ok, out = run(["gh", "api", "user", "--jq", ".login"])
        _auth_user_cache = out.strip() if ok and out.strip() else ""
    return _auth_user_cache


def dest_candidates(root, repo):
    owner, _, name = repo.partition("/")
    legacy = root / repo.replace("/", "__")
    if owner and owner.lower() == authenticated_user().lower():
        return [root / name, legacy]
    return [legacy, root / name]


def _origin_matches(dest, repo):
    ok, url = run(["git", "-C", str(dest), "remote", "get-url", "origin"])
    if not ok:
        return False
    match = GITHUB_URL_RE.search(url.strip())
    return bool(match and match.group(1).lower() == repo.lower())


def resolve_dest(root, repo):
    fallback = None
    for cand in dest_candidates(root, repo):
        if (cand / ".git").exists():
            if _origin_matches(cand, repo):
                return cand
            continue
        if not cand.exists() and fallback is None:
            fallback = cand
    return fallback


def scan_folder(root):
    found = {}
    if not root.is_dir():
        return found
    for child in sorted(root.iterdir()):
        if not child.is_dir() or not (child / ".git").exists():
            continue
        ok, url = run(["git", "-C", str(child), "remote", "get-url", "origin"])
        if not ok:
            continue
        match = GITHUB_URL_RE.search(url.strip())
        if match:
            found[match.group(1)] = child
    return found


def sync_repo(repo, root, use_ssh=False):
    dest = resolve_dest(root, repo)
    if dest is None:
        primary = dest_candidates(root, repo)[0]
        return ERROR, f"name conflict: '{primary}' exists but belongs to a different repository"
    if (dest / ".git").exists():
        ok, out = run(["git", "-C", str(dest), "fetch", "--all", "--prune"])
        if not ok:
            return ERROR, f"fetch failed:\n{out.strip()}"
        ok, _branch = run(["git", "-C", str(dest), "rev-parse", "--abbrev-ref", "HEAD"])
        if ok:
            pulled, out = run(["git", "-C", str(dest), "pull", "--ff-only"])
            if not pulled:
                return ERROR, f"pull failed (uncommitted changes?):\n{out.strip()}"
        return UPDATED, ""
    url = f"git@github.com:{repo}.git" if use_ssh else repo
    ok, out = run(["gh", "repo", "clone", url, str(dest)])
    return (CLONED, "") if ok else (ERROR, f"clone failed:\n{out.strip()}")
