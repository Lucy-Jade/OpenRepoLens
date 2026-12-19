"""Read local Git objects without checking out or importing the project."""

import io
import os
import subprocess
from datetime import datetime, timezone
from pathlib import Path


def _git(repo, *args, data=None):
    command = ["git", "--no-pager", "--no-replace-objects", "-C",
               str(Path(repo).resolve()), *args]
    result = subprocess.run(
        command, input=data, capture_output=True,
        env={**os.environ, "GIT_OPTIONAL_LOCKS": "0", "GIT_TERMINAL_PROMPT": "0"},
    )
    if result.returncode:
        raise ValueError(result.stderr.decode("utf-8", "replace").strip())
    return result.stdout


def resolve(repo, ref):
    """Peel a revision, including annotated tags, to a full commit ID."""
    raw = _git(repo, "rev-parse", "--verify", "--end-of-options", f"{ref}^{{commit}}")
    return raw.strip().decode("ascii")


def commits(repo, ref):
    """List reachable commits in topological order, children before parents.

    Use Git's mailmap-aware author display name, and UTC *committer* dates.
    Merge commits count once but have no diff. A rename is counted as a
    deletion plus an addition. Binary changes count as touches only.
    """
    sha = resolve(repo, ref)
    log = _git(
        repo, "-c", f"mailmap.blob={sha}:.mailmap", "log", "--topo-order",
        "--no-color", "--no-notes", "--no-show-signature", "--encoding=UTF-8",
        "--format=%x00%H%x00%ct%x00%aN%x00%s%x00%P",
        "--numstat", "-z", "--root", "--no-diff-merges", "--no-renames",
        "--no-ext-diff", "--no-textconv", sha, "--",
    )
    # The empty token starts each header. Consume its five fields by position:
    # a root's parent list and a subject can themselves be empty. With -z and
    # rename detection off, one numstat token always describes exactly one path.
    tokens = iter(log.decode("utf-8", "replace").removesuffix("\0").split("\0"))
    rows = []
    for token in tokens:
        if token == "":
            commit_id, timestamp, author, subject, parents = (
                next(tokens), next(tokens), next(tokens), next(tokens), next(tokens)
            )
            date = datetime.fromtimestamp(int(timestamp), timezone.utc).date()
            row = dict(sha=commit_id, date=date.isoformat(), author=author,
                       subject=subject, merge=len(parents.split()) > 1,
                       added=0, deleted=0, files=[])
            rows.append(row)
        else:
            added, deleted, path = token.lstrip("\n").split("\t", 2)
            row["files"].append(path)
            if added != "-":
                row["added"] += int(added)
                row["deleted"] += int(deleted)
    return rows


def snapshot(repo, ref):
    """Read regular .py blobs at one revision in bulk. Skip symlinks/submodules."""
    sha = resolve(repo, ref)
    tree = _git(repo, "ls-tree", "--full-tree", "-rz", sha)
    files = {}
    for record in tree.split(b"\0"):
        if record.endswith(b".py"):
            details, path = record.split(b"\t", 1)
            mode, kind, oid = details.split()
            if kind == b"blob" and mode.startswith(b"100"):
                files[path.decode("utf-8", "replace")] = oid
    if not files:
        return {}
    # Request each distinct blob once. File contents can contain NUL, line
    # separators or any byte, so read exactly the size from each response.
    ids = dict.fromkeys(files.values())
    stream = io.BytesIO(_git(repo, "cat-file", "--batch", data=b"\n".join(ids) + b"\n"))
    blobs = {}
    for oid in ids:
        actual, kind, size = stream.readline().split()
        if actual != oid or kind != b"blob":
            raise ValueError("Unexpected Git object in snapshot")
        blobs[oid] = stream.read(int(size))
        if stream.read(1) != b"\n":
            raise ValueError("Truncated Git blob")
    return {path: blobs[oid] for path, oid in files.items()}
