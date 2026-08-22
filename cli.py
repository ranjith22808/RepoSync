import argparse
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import repo_sync as rs


def main():
    parser = argparse.ArgumentParser(
        description="Clone/sync all GitHub repositories of a user or org to a local folder."
    )
    parser.add_argument("dest", type=Path, help="Target folder, e.g. E:\\GitHubBackup")
    parser.add_argument("--user", help="GitHub username (default: authenticated user)")
    parser.add_argument("--org", help="GitHub organization name")
    parser.add_argument("--include-forks", action="store_true", help="Also include forks")
    parser.add_argument("--ssh", action="store_true", help="Clone over SSH instead of HTTPS")
    parser.add_argument("--jobs", type=int, default=4, help="Parallel clones (default: 4)")
    args = parser.parse_args()

    args.dest.mkdir(parents=True, exist_ok=True)

    if not rs.gh_authenticated():
        sys.exit("GitHub CLI is not authenticated. Run:  gh auth login")

    try:
        repos = rs.list_repos(args.user, args.org, args.include_forks)
    except RuntimeError as exc:
        sys.exit(f"Failed to list repositories:\n{exc}")

    print(f"Found {len(repos)} repository(ies). Syncing to {args.dest}\n")

    failed = []
    with ThreadPoolExecutor(max_workers=max(args.jobs, 1)) as pool:
        futures = {pool.submit(rs.sync_repo, r, args.dest, args.ssh): r for r in repos}
        for future in as_completed(futures):
            repo = futures[future]
            status, detail = future.result()
            print(f"[{status}] {repo}" + (f"\n{detail}" if detail else ""))
            if status == rs.ERROR:
                failed.append(repo)

    print(f"\nDone. {len(repos) - len(failed)} synced, {len(failed)} failed.")
    if failed:
        sys.exit(1)


if __name__ == "__main__":
    main()
