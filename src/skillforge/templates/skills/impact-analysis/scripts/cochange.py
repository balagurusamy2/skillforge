#!/usr/bin/env python3
"""Find files that historically change together with a target (hidden coupling). Stdlib only.

Usage: python3 cochange.py --target <path-substring> [--months 24] [--top 25] [--min 2] [--root .]
"""
import argparse
import subprocess
from collections import Counter


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--target", required=True, help="substring of the file path(s) to analyse")
    ap.add_argument("--months", type=int, default=24)
    ap.add_argument("--top", type=int, default=25)
    ap.add_argument("--min", type=int, default=2, help="minimum shared commits")
    ap.add_argument("--max-files", type=int, default=50,
                    help="ignore commits touching more files than this (bulk reformat/merges)")
    ap.add_argument("--root", default=".")
    a = ap.parse_args()

    out = subprocess.run(
        ["git", "-C", a.root, "log", f"--since={a.months}.months", "--no-merges",
         "--name-only", "--format=format:__C__"], capture_output=True, text=True, check=True).stdout

    commits = [set(filter(None, c.strip().splitlines())) for c in out.split("__C__")]
    commits = [c for c in commits if c and len(c) <= a.max_files]
    hits = [c for c in commits if any(a.target in f for f in c)]
    if not hits:
        print(f"No commits in the last {a.months} months touch '{a.target}'.")
        return
    co = Counter()
    for c in hits:
        for f in c:
            if a.target not in f:
                co[f] += 1
    print(f"'{a.target}' changed in {len(hits)} commits (last {a.months} months).")
    print(f"{'shared':>6}  {'ratio':>5}  file")
    for f, n in co.most_common(a.top):
        if n < a.min:
            break
        print(f"{n:>6}  {n / len(hits):>5.0%}  {f}")


if __name__ == "__main__":
    main()
