#!/usr/bin/env python3
"""Keep the Graphify graph fresh after pull / merge / rebase / branch switch, not only after commits.

`graphify hook install` adds a post-commit hook. Git does not run post-commit on `git pull`,
`git rebase` or `git checkout`, so this adds post-merge, post-rewrite and post-checkout hooks
that simply call the existing post-commit hook. `git fetch` alone changes no files, so it needs none.

Usage: python3 refresh_hooks.py [--root .] [--force] [--remove]
"""
import argparse
import stat
import subprocess
import sys
from pathlib import Path

MARK = "# managed-by: skillforge impact-analysis"
HOOKS = {
    # git pull (merge or fast-forward)
    "post-merge": 'SKILLFORGE_REBUILD=1 exec "$(dirname "$0")/post-commit"',
    # git pull --rebase, git rebase, git commit --amend (rebase dir still exists here,
    # so SKILLFORGE_REBUILD=1 bypasses the post-commit rebase guard)
    "post-rewrite": 'SKILLFORGE_REBUILD=1 exec "$(dirname "$0")/post-commit"',
    # branch switch only ($3 = 1), not single-file checkouts
    "post-checkout": '[ "$3" = "1" ] && [ "$1" != "$2" ] && SKILLFORGE_REBUILD=1 exec "$(dirname "$0")/post-commit"\nexit 0',
}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=".")
    ap.add_argument("--force", action="store_true", help="overwrite existing hooks")
    ap.add_argument("--remove", action="store_true")
    ap.add_argument("--no-checkout", action="store_true",
                    help="don't rebuild on branch switch (use when graph builds are slow; "
                         "changes.py reads the working tree, so branch diffs stay exact)")
    a = ap.parse_args()
    if a.no_checkout:
        HOOKS.pop("post-checkout")

    hooks_dir = Path(subprocess.run(["git", "-C", a.root, "rev-parse", "--git-path", "hooks"],
                                    capture_output=True, text=True, check=True).stdout.strip())
    if not hooks_dir.is_absolute():
        hooks_dir = Path(a.root) / hooks_dir
    post_commit = hooks_dir / "post-commit"

    guard_start, guard_end = "# >>> skillforge rebase guard", "# <<< skillforge rebase guard"
    if a.remove:
        for name in HOOKS:
            p = hooks_dir / name
            if p.exists() and MARK in p.read_text(errors="ignore"):
                p.unlink()
                print(f"removed {name}")
        if post_commit.exists() and guard_start in post_commit.read_text():
            t = post_commit.read_text()
            s, e = t.index(guard_start), t.index(guard_end) + len(guard_end) + 1
            post_commit.write_text(t[:s] + t[e:])
            print("removed rebase guard from post-commit")
        return

    if not post_commit.exists():
        sys.exit("No post-commit hook found. Run `graphify hook install` first, then re-run this.")
    if "graphify" not in post_commit.read_text(errors="ignore").lower():
        print("warning: post-commit hook does not mention graphify; it will be chained anyway.")

    # Git runs post-commit once per replayed commit during a rebase. Make graphify's hook
    # wait for the end of the rebase (post-rewrite then rebuilds once).
    pc = post_commit.read_text(errors="ignore")
    if guard_start not in pc:
        lines = pc.splitlines(keepends=True)
        head = lines[0] if lines and lines[0].startswith("#!") else "#!/bin/sh\n"
        rest = lines[1:] if lines and lines[0].startswith("#!") else lines
        guard = (f"{guard_start}\n_gd=\"$(git rev-parse --absolute-git-dir 2>/dev/null)\"\n"
                 '[ -z "$SKILLFORGE_REBUILD" ] && { [ -d "$_gd/rebase-merge" ] || '
                 '[ -d "$_gd/rebase-apply" ]; } && exit 0\n'
                 f"{guard_end}\n")
        post_commit.write_text(head + guard + "".join(rest))
        print("guard  post-commit (skip during rebase; rebuild once at the end)")

    for name, body in HOOKS.items():
        p = hooks_dir / name
        if p.exists() and MARK not in p.read_text(errors="ignore") and not a.force:
            print(f"skip   {name} (exists and not ours; use --force or merge it by hand)")
            continue
        # Skip work that is already done: rebuild only if the graph is older than the last
        # HEAD change (.git/logs/HEAD). post-checkout also fires at the START of a rebase;
        # skip it there - post-rewrite rebuilds once at the end.
        guard = ('cd "$(git rev-parse --show-toplevel)" || exit 0\n'
                 'GITDIR="$(git rev-parse --absolute-git-dir)"\n')
        if name == "post-checkout":
            guard += ('{ [ -d "$GITDIR/rebase-merge" ] || [ -d "$GITDIR/rebase-apply" ]; } '
                      '&& exit 0\n')
        guard += ('[ -n "$(find graphify-out -maxdepth 1 -type f -newer "$GITDIR/logs/HEAD" '
                  '2>/dev/null | head -1)" ] && exit 0\n')
        p.write_text(f"#!/bin/sh\n{MARK}\n{guard}{body}\n")
        p.chmod(p.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
        print(f"write  {name}")
    print("Graph will now rebuild after commit, pull, rebase and branch switch.")


if __name__ == "__main__":
    main()
