"""A homr fork's token sets, dumped to JSON so the vocabulary can be checked without homr.

Two sides in one file, like the geometry engines. Inside a fork's venv, the script reads
homr's Vocabulary (its branches: rhythm, lift, articulation, pitch, slur, position) and
the fork's commit, and writes them:

    <venv python> dump_homr_tokens.py <fork> <output.json>

On the app side, dump(fork, output) runs the script with that fork's venv python (the
one its geometry engine uses) and returns what it wrote.

The commit is the one pip recorded for an install from git (Eero's fork); for an
editable install, the HEAD of its folder when that folder is the top of a git working
copy (liebharc's, in homr-upstream); else the hash at the end of homr's version.
"""
import json
import os
import re
import subprocess
import sys
from typing import Callable, Dict, List, Optional
from urllib.parse import unquote, urlparse

BRANCHES = ("rhythm", "lift", "articulation", "pitch", "slur", "position")
REPOSITORIES = {"eerovil": "eerovil/homr", "liebharc": "liebharc/homr"}

_VERSION_HASH = re.compile(r"\+g?([0-9a-f]{7,40})$")


def tokens_of(vocabulary) -> Dict[str, List[str]]:
    """Each branch the vocabulary has, as a sorted list of its tokens."""
    return {branch: sorted(str(token) for token in getattr(vocabulary, branch))
            for branch in BRANCHES if hasattr(vocabulary, branch)}


def git_head(folder: str) -> Optional[str]:
    """HEAD of the git working copy whose top is `folder`, or None."""
    try:
        top = subprocess.run(["git", "-C", folder, "rev-parse", "--show-toplevel"],
                             capture_output=True, text=True)
        if top.returncode != 0 or os.path.realpath(top.stdout.strip()) != os.path.realpath(folder):
            return None
        head = subprocess.run(["git", "-C", folder, "rev-parse", "HEAD"],
                              capture_output=True, text=True)
    except OSError:
        return None
    if head.returncode != 0:
        return None
    return head.stdout.strip() or None


def commit_of(direct_url: Optional[str], version: Optional[str],
              head_of: Callable[[str], Optional[str]] = git_head) -> Optional[str]:
    """The fork's commit, by the rules in the module's description; None when none tells."""
    try:
        data = json.loads(direct_url) if direct_url else {}
    except ValueError:
        data = {}
    commit = (data.get("vcs_info") or {}).get("commit_id")
    if commit:
        return commit
    url = data.get("url") or ""
    if url.startswith("file://"):
        head = head_of(unquote(urlparse(url).path))
        if head:
            return head
    match = _VERSION_HASH.search(version or "")
    return match.group(1) if match else None


def venv_python(fork: str) -> str:
    """The venv python the fork's geometry engine uses."""
    from . import homr_geometry_eerovil, homr_geometry_liebharc
    engines = {"eerovil": homr_geometry_eerovil, "liebharc": homr_geometry_liebharc}
    return engines[fork].venv_python()


def dump(fork: str, output: str, python: Optional[str] = None) -> Dict:
    """Run the script with the fork's venv python; returns the token record it wrote (app side)."""
    from .geometry_process import EngineFailed, EngineUnavailable
    python = python or venv_python(fork)
    if not os.access(python, os.X_OK):
        raise EngineUnavailable(f"no venv python at {python}")
    done = subprocess.run([python, os.path.abspath(__file__), fork, output],
                          capture_output=True, text=True)
    if done.returncode != 0 or not os.path.exists(output):
        raise EngineFailed(f"dump_homr_tokens.py exited {done.returncode}:\n"
                           + (done.stdout + done.stderr)[-2000:])
    with open(output, encoding="utf-8") as f:
        return json.load(f)


# Inside the fork's venv

def _main(argv: List[str]) -> int:
    if len(argv) != 3:
        print("usage: dump_homr_tokens.py <fork> <output.json>", file=sys.stderr)
        return 2
    fork, output = argv[1], argv[2]
    from importlib import metadata
    from homr.transformer.vocabulary import Vocabulary
    tokens = tokens_of(Vocabulary())
    try:
        distribution = metadata.distribution("homr")
        direct_url, version = distribution.read_text("direct_url.json"), distribution.version
    except metadata.PackageNotFoundError:
        direct_url, version = None, None
    record = {"fork": fork, "repository": REPOSITORIES.get(fork, fork),
              "commit": commit_of(direct_url, version), "tokens": tokens}
    with open(output, "w", encoding="utf-8") as f:
        json.dump(record, f, ensure_ascii=False, indent=2)
    count = sum(len(branch) for branch in tokens.values())
    print(f"{fork}: {count} tokens in {len(tokens)} branches, commit {record['commit']}, "
          f"written to {output}")
    return 0


if __name__ == "__main__":
    sys.exit(_main(sys.argv))
