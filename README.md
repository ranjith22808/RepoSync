# GitHub Repo Sync (Clone / Update / Restore)

A small Python toolkit to back up every GitHub repository of your account or an
organization onto an external HDD, with a desktop GUI and a CLI.

No third-party Python packages required - standard library only.

## The 3 features

| # | Feature | What it does |
|---|---------|--------------|
| 1 | **Clone Missing** | Downloads any repository that is not yet on disk |
| 2 | **Sync Existing** | Updates already-cloned repos (`git fetch --all --prune` + fast-forward pull) |
| 3 | **Scan / Restore** | Scans a folder, matches local copies against GitHub, and restores anything missing |

## Requirements

- Python 3.10+
- [git](https://git-scm.com/)
- [GitHub CLI](https://cli.github.com/) - authenticate once:

```powershell
gh auth login
```

Private repositories work automatically because `gh` handles the credentials.

## GUI

```powershell
python gui.py
```

1. Choose the destination folder (e.g. `E:\GitHubBackup`)
2. Optionally set a **User** or **Org** (leave blank = your own account)
3. Click **Load from GitHub** to list repositories and see which are on disk
4. Use **Clone Missing**, **Sync Existing**, or **Sync All**

Your own repositories are stored as plain folders (`E:\RepoBackup\StaffManager`).
Forks and repos from orgs or other users keep an `owner__name` prefix so they
never collide with your own. Backups made with the older `owner__name` layout
are detected via their git remote and updated in place - nothing is re-cloned.
Settings are remembered between runs.

## CLI

```powershell
python cli.py E:\GitHubBackup
python cli.py E:\GitHubBackup --include-forks --jobs 8
python cli.py E:\GitHubBackup --org my-organisation
```

Existing repos are updated in place; missing ones are cloned. Safe to run
repeatedly as a scheduled backup.

## Notes

- Syncs use `--ff-only`, so uncommitted local changes are never overwritten -
  the repo is reported as failed instead so you can fix it manually.
- This backs up the default branch working copy. Uncommitted changes made on
  other machines are not captured.
