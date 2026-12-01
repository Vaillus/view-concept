"""Start a new agent session from the page, or from another computer: open a terminal
window in a project and type the command that starts Claude Code on a skill there.

The skill drives the session from that terminal, as when the user starts it by hand: it
creates the session and runs `view-concept open`, which brings the page to it. The agent
runs in auto mode (`--permission-mode auto`): an action the user's settings do not allow
in advance is approved or refused at once by Claude Code's automatic check, and nobody is
asked, so a session started from the phone never waits on a permission prompt in a
terminal window the phone cannot see. A session started by hand keeps its own mode.

From the tap on Start until its agent opens the session, the launch is a pending launch:
every page's sidebar shows it under its project, « starting », then « not started » once
PENDING_FOR seconds went by (the page reads `at`). It gives way to the first session
created in that project after it; × removes it. The pending launches live in
<home>/launches.json, for every page of the server.

« Resume agent », in the page of a session no agent listens to, starts a new agent
conversation on the session's skill in the same way (`resume_command`), in the
session's repository: the skill opens the session again and arms its comment channel.
It adds no pending launch, since no session is created: the page's listening mark
turns on when the agent's watch starts.

The terminal window is a Ghostty window on a Mac, and elsewhere a window of a tmux
session (`VIEW_CONCEPT_TMUX`, "view-concept" by default, created when missing), which a
machine with no screen can open: `tmux attach -t view-concept` shows the agents.

A handoff is a launch asked by another computer. The **session host** is the machine
whose server holds the sessions and runs their agents. A computer whose
`VIEW_CONCEPT_HOST` holds the host's page address creates no session of its own:
`view-concept handoff` sends the skill, the request, the conversation that led to it and
the repository's state to the host (`handoff`), which starts the agent in its own clone
of the repository (`clone_for`, `checkout`), cloned from the remote when it has none.
The host takes the code from the repository's remote, never from the computer: a handoff
is refused while the computer has uncommitted changes or commits it did not push
(`repo_state`), with every problem found and the command that fixes each. The conversation
reaches the agent as a file of <home>/launches/, named at the end of its request
(`[request transcript: <path>]`); the skill makes it the session's request transcript."""

from __future__ import annotations

import json
import os
import shlex
import subprocess
import sys
import threading
import urllib.error
import urllib.request
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from .store import (
    HOME,
    WORKTREES_DIR,
    SessionError,
    _read_json,
    _write_json,
    project_of,
    slugify,
)

# The skills a session can start on, in the order the page offers them.
SKILLS = ("build-feature", "triage-code", "review-docs", "view-concept")
# The skills that create their own branch and worktree: a launch takes no worktree for them,
# or the session would run in one and write in the other.
OWN_WORKTREE = ("review-docs",)
# The permission mode every launch starts the agent in (see the module's docstring).
PERMISSION_MODE = "auto"
# After this many seconds with no session, a pending launch reads « not started ».
PENDING_FOR = 300
LAUNCHES = HOME / "launches.json"
# The request transcripts handed off by other computers, one file per launch.
TRANSCRIPTS = HOME / "launches"
# Where a launch with no repository runs (an explanation handed off from outside a repo).
WORKDIR = HOME / "workdir"
# The session host's page address, set on a computer that hands its sessions off to it.
HOST_ENV = "VIEW_CONCEPT_HOST"
# The folders whose direct subfolders are the host's clones, separated as in PATH.
PROJECTS_ENV = "VIEW_CONCEPT_PROJECTS"
# The tmux session whose windows hold the agents, where there is no Ghostty.
TMUX_ENV = "VIEW_CONCEPT_TMUX"
# How long the host may take to clone a repository it has no clone of.
CLONE_TIMEOUT = 540
# A handoff waits this long for the host, which fetches (or clones) the repository
# before it answers.
HANDOFF_TIMEOUT = CLONE_TIMEOUT + 120
_LOCK = threading.Lock()

# A new Ghostty window opened in a folder, with a line typed into its shell. The shell is
# the user's login shell, so `claude` is found as in any terminal they open; the window
# stays at a prompt when the agent exits. Folder and line come as arguments, never
# spliced into the script.
GHOSTTY_SCRIPT = """
on run argv
  tell application "Ghostty"
    set cfg to new surface configuration
    set initial working directory of cfg to item 1 of argv
    set initial input of cfg to item 2 of argv
    new window with configuration cfg
    activate
  end tell
end run
"""


def command(skill: str, request: str, worktree: str = "", transcript: Path | None = None) -> str:
    """The shell line that starts Claude Code on `skill` with the user's request. With
    `worktree`, Claude Code first creates that git worktree and runs in it; a skill of
    OWN_WORKTREE refuses one. With `transcript`, the request ends with the path of the
    handed-off conversation, for the skill to make the request transcript of."""
    if skill not in SKILLS:
        raise SessionError(f"unknown skill {skill!r}; one of {', '.join(SKILLS)}")
    if not request.strip():
        raise SessionError("describe the feature")
    if worktree and skill in OWN_WORKTREE:
        raise SessionError(f"{skill} creates its own worktree; start it with none")
    args = ["claude", "--permission-mode", PERMISSION_MODE]
    if worktree:
        args += ["-w", slugify(worktree)]
    prompt = f"/{skill} {request.strip()}"
    if transcript:
        prompt += f" [request transcript: {transcript}]"
    args.append(prompt)
    return shlex.join(args)


def resume_command(skill: str, slug: str) -> str:
    """The shell line that starts Claude Code on `skill` to take an existing session up
    again, in auto mode."""
    if skill not in SKILLS:
        raise SessionError(f"unknown skill {skill!r}; one of {', '.join(SKILLS)}")
    prompt = f"/{skill} resume the session {slug}"
    return shlex.join(["claude", "--permission-mode", PERMISSION_MODE, prompt])


def resume_folder(repo: str) -> str:
    """Where the agent that resumes a session runs: the session's repository, or the
    work folder for a session with none. Refused when the repository is not on this
    machine (a session copied from another computer keeps that computer's path)."""
    if not repo:
        return str(workdir())
    if not Path(repo).is_dir():
        raise SessionError(
            f"the session's repository, {repo}, is not on this machine: its agent cannot run here"
        )
    return repo


def open_terminal(folder: str, line: str) -> None:
    """Open a terminal window in `folder` and type `line` into its shell: a Ghostty
    window on a Mac, a window of the tmux session elsewhere."""
    if not Path(folder).is_dir():
        raise SessionError(f"no folder {folder!r}")
    if sys.platform == "darwin":
        _open_ghostty(folder, line)
    else:
        _open_tmux(folder, line)


def _open_ghostty(folder: str, line: str) -> None:
    try:
        done = subprocess.run(
            ["osascript", "-", folder, line + "\n"],
            input=GHOSTTY_SCRIPT,
            capture_output=True,
            text=True,
            timeout=15,
        )
    except (OSError, subprocess.SubprocessError) as e:
        raise SessionError(f"could not open Ghostty: {e}") from e
    if done.returncode:
        raise SessionError(f"could not open Ghostty: {done.stderr.strip()}")


def _tmux(*args: str) -> str:
    try:
        done = subprocess.run(["tmux", *args], capture_output=True, text=True, timeout=15)
    except (OSError, subprocess.SubprocessError) as e:
        raise SessionError(f"could not run tmux: {e}") from e
    if done.returncode:
        raise SessionError(f"tmux {args[0]} failed: {done.stderr.strip()}")
    return done.stdout.strip()


def _open_tmux(folder: str, line: str) -> None:
    """A new window of the tmux session, named after the folder, with `line` typed into
    its shell: the shell is the user's, and the window stays at a prompt when the agent
    exits, as a Ghostty window does."""
    session = os.environ.get(TMUX_ENV) or "view-concept"
    name = Path(folder).name[:24] or "agent"
    shape = ["-n", name, "-c", folder, "-P", "-F", "#{pane_id}"]
    try:
        _tmux("has-session", "-t", f"={session}")
    except SessionError:
        pane = _tmux("new-session", "-d", "-s", session, *shape)
    else:
        pane = _tmux("new-window", "-d", "-t", f"={session}:", *shape)
    _tmux("send-keys", "-t", pane, "-l", line)
    _tmux("send-keys", "-t", pane, "Enter")


# ---- handoff: a launch asked by another computer ----


def _git(
    folder: str | Path, *args: str, timeout: int = 20, env: dict[str, str] | None = None
) -> subprocess.CompletedProcess[str]:
    try:
        return subprocess.run(
            ["git", "-C", str(folder), *args],
            capture_output=True,
            text=True,
            timeout=timeout,
            env={**os.environ, **env} if env else None,
        )
    except (OSError, subprocess.SubprocessError) as e:
        raise SessionError(f"could not run git in {folder}: {e}") from e


def repo_key(remote: str) -> str:
    """What two addresses of one repository share: its last two path components, in lower
    case, without `.git` (`git@github.com:Me/shop.git`, `https://github.com/me/shop` and
    an SSH alias `git@gh-shop:Me/shop.git` all give `me/shop`)."""
    path = remote.strip().removesuffix("/").removesuffix(".git").replace(":", "/")
    return "/".join(path.split("/")[-2:]).lower()


def repo_state(repo: str) -> dict[str, str]:
    """What the host needs to take over the work in `repo`: {remote, branch, commit},
    `branch` being the remote branch that holds the commit (`pushed_branch`). Refused
    while the host could not get the same code from the remote: uncommitted changes
    (untracked files included), a detached HEAD, a commit on no remote branch. The
    refusal lists every problem found, so that one round fixes them all."""
    remote = _git(repo, "remote", "get-url", "origin")
    if remote.returncode:
        raise SessionError(f"{repo} has no `origin` remote: the session host cannot get its code")
    problems = []
    dirty = _git(repo, "status", "--porcelain").stdout.strip()
    if dirty:
        problems.append(
            "uncommitted changes would not reach the session host; commit and push them, "
            f"or stash them:\n{dirty}"
        )
    branch = _git(repo, "rev-parse", "--abbrev-ref", "HEAD").stdout.strip()
    commit = _git(repo, "rev-parse", "HEAD").stdout.strip()
    pushed = ""
    if not branch or branch == "HEAD":
        problems.append(f"{repo} is on no branch: check one out before the handoff")
    else:
        pushed, problem = pushed_branch(repo, branch, commit)
        if problem:
            problems.append(problem)
    if problems:
        listed = "\n".join(f"- {x}" for x in problems)
        raise SessionError(listed if len(problems) > 1 else problems[0])
    return {"remote": remote.stdout.strip(), "branch": pushed, "commit": commit}


def _remote_commit(repo: str, name: str) -> str:
    return _git(repo, "rev-parse", "--verify", "-q", f"refs/remotes/origin/{name}").stdout.strip()


def _is_ancestor(repo: str, older: str, newer: str) -> bool:
    return _git(repo, "merge-base", "--is-ancestor", older, newer).returncode == 0


def pushed_branch(repo: str, branch: str, commit: str) -> tuple[str, str]:
    """The branch of `origin` that is at `commit`, as this computer last saw the remote:
    the branch of the same name, else the branch `branch` follows (its upstream, which
    may have another name). Returns (that name, "") or ("", why not, with the command
    that fixes it): not on the remote, ahead of it, behind it, or diverged from it (after
    a rebase, where only a forced push would replace it, so the fix offered first is a
    push under a new name)."""
    if _remote_commit(repo, branch) == commit:
        return branch, ""
    upstream = _git(repo, "rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{upstream}")
    up = upstream.stdout.strip().removeprefix("origin/") if not upstream.returncode else ""
    if up and up == upstream.stdout.strip():
        up = ""  # an upstream on another remote: the host fetches origin only
    if up and _remote_commit(repo, up) == commit:
        return up, ""
    # Compared with the remote branch of the same name, else with the upstream.
    name = branch if _remote_commit(repo, branch) else up if _remote_commit(repo, up) else ""
    if not name:
        return "", f"the branch {branch!r} is not on the remote; run `git push -u origin {branch}`"
    there = f"origin/{name}"
    follows = " (the branch it follows)" if name != branch else ""
    target = f"HEAD:{name}" if name != branch else branch
    if _is_ancestor(repo, there, commit):
        return "", (
            f"the branch {branch!r} has commits {there}{follows} lacks; "
            f"run `git push origin {target}`"
        )
    if _is_ancestor(repo, commit, there):
        return "", (
            f"{there}{follows} has commits the branch {branch!r} lacks; "
            "run `git pull --ff-only`, then hand off again"
        )
    new = f"{branch}-2"
    return "", (
        f"the branch {branch!r} and {there}{follows} have diverged (a rebase or an amend "
        "since the last push), so a plain push is refused. Push it under a new name: "
        f"`git push -u origin HEAD:{new}`; or, if nobody else works on {there}, replace it: "
        f"`git push --force-with-lease origin {target}`"
    )


def project_folders() -> list[Path]:
    """The folders the host looks for its clones in: `VIEW_CONCEPT_PROJECTS`, `~/code` by
    default."""
    named = os.environ.get(PROJECTS_ENV) or str(Path.home() / "code")
    return [Path(x).expanduser() for x in named.split(os.pathsep) if x]


def find_clone(remote: str, folders: list[Path] | None = None) -> Path | None:
    """The host's clone of the repository at `remote`: the first direct subfolder of the
    project folders whose `origin` names the same repository (`repo_key`); None when
    there is none."""
    folders = project_folders() if folders is None else folders
    key = repo_key(remote)
    for folder in folders:
        for sub in sorted(folder.iterdir()) if folder.is_dir() else []:
            if not (sub / ".git").exists():
                continue
            origin = _git(sub, "remote", "get-url", "origin")
            if not origin.returncode and repo_key(origin.stdout) == key:
                return sub
    return None


def https_address(remote: str) -> str:
    """The GitHub https address of an SSH address (`git@github.com:Me/shop.git`,
    `ssh://git@github.com/Me/shop.git`, an alias `git@gh-shop:Me/shop.git` all give
    `https://github.com/Me/shop.git`); "" for any other address. A host that signs in
    to GitHub over https (`gh auth`) has no SSH key to clone with."""
    remote = remote.strip()
    scp_like = "@" in remote.split(":", 1)[0] and "://" not in remote
    if not (remote.startswith("ssh://") or scp_like):
        return ""
    path = remote.removesuffix("/").removesuffix(".git").replace(":", "/")
    return f"https://github.com/{'/'.join(path.split('/')[-2:])}.git"


def clone_for(remote: str, folders: list[Path] | None = None) -> Path:
    """The host's clone of the repository at `remote` (`find_clone`), cloned into the
    first project folder when the host has none: from `remote`, then from its GitHub
    https address (`https_address`) when that fails. Git asks nothing while it clones
    (the server has no terminal to answer in); a refused clone names the command to run
    on the host."""
    folders = project_folders() if folders is None else folders
    found = find_clone(remote, folders)
    if found:
        return found
    key = repo_key(remote)
    if not folders:
        raise SessionError(f"the session host has no clone of {key} and no projects folder")
    dest = folders[0] / key.split("/")[-1]
    if dest.exists():
        raise SessionError(
            f"the session host has no clone of {key}, and {dest} is taken by something else: "
            f"clone it in another of {', '.join(str(f) for f in folders)}"
        )
    folders[0].mkdir(parents=True, exist_ok=True)
    quiet = {"GIT_TERMINAL_PROMPT": "0", "GIT_SSH_COMMAND": "ssh -o BatchMode=yes"}
    tried = []
    for address in dict.fromkeys(x for x in (remote.strip(), https_address(remote)) if x):
        cloned = _git(folders[0], "clone", address, str(dest), timeout=CLONE_TIMEOUT, env=quiet)
        if not cloned.returncode:
            return dest
        tried.append(f"{address}: {cloned.stderr.strip()}")
    last = https_address(remote) or remote.strip()
    raise SessionError(
        f"the session host has no clone of {key} and could not clone it:\n"
        + "\n".join(tried)
        + f"\nRun `git clone {last} {dest}` on the session host"
    )


def _checked_out(clone: Path, branch: str) -> Path | None:
    """The checkout of `clone` (its main one or a worktree) that has `branch` checked out."""
    folder = None
    for row in _git(clone, "worktree", "list", "--porcelain").stdout.splitlines():
        if row.startswith("worktree "):
            folder = Path(row.removeprefix("worktree "))
        elif row == f"branch refs/heads/{branch}":
            return folder
    return None


def checkout(clone: Path, branch: str, commit: str) -> Path:
    """The folder of the host where the agent finds `branch` at `commit`, the state the
    other computer pushed: the checkout that already has the branch, moved forward to the
    remote branch, else a new worktree of `clone` on it
    (<clone>/.claude/worktrees/<branch>). Refused when the remote branch is not at
    `commit`, when the host's checkout of the branch has uncommitted changes, and when
    its branch holds commits the remote lacks."""
    fetched = _git(clone, "fetch", "origin", timeout=120)
    if fetched.returncode:
        raise SessionError(f"the session host could not fetch {clone}: {fetched.stderr.strip()}")
    there = _git(clone, "rev-parse", "--verify", "-q", f"refs/remotes/origin/{branch}")
    if there.stdout.strip() != commit:
        raise SessionError(f"the remote branch {branch!r} is not at {commit[:9]}: push it first")
    folder = _checked_out(clone, branch)
    if folder is None:
        folder = Path(f"{clone}{WORKTREES_DIR}{slugify(branch)}")
        added = _git(clone, "worktree", "add", str(folder), branch, timeout=60)
        if added.returncode:
            raise SessionError(
                f"the session host could not check out {branch!r}: {added.stderr.strip()}"
            )
    elif _git(folder, "status", "--porcelain").stdout.strip():
        raise SessionError(f"the session host has uncommitted changes on {branch!r}, in {folder}")
    moved = _git(folder, "merge", "--ff-only", f"origin/{branch}", timeout=60)
    if moved.returncode:
        raise SessionError(
            f"the session host's {branch!r} has commits the remote lacks, in {folder}: "
            "push them from the host first"
        )
    return folder


def workdir() -> Path:
    """The folder a launch with no repository runs in."""
    WORKDIR.mkdir(parents=True, exist_ok=True)
    return WORKDIR


def save_transcript(text: str, folder: Path | None = None) -> Path:
    """Keep a handed-off conversation on the host, for the agent's skill to read."""
    folder = folder or TRANSCRIPTS
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{uuid.uuid4().hex[:12]}.md"
    path.write_text(text, "utf-8")
    return path


def host() -> str:
    """The session host's page address on this computer, "" on the host itself and on a
    computer that keeps its own sessions."""
    return os.environ.get(HOST_ENV, "").strip().rstrip("/")


def handoff(skill: str, request: str, repo: str = "", transcript: str = "") -> dict[str, Any]:
    """Ask the session host to start `skill` on `request`: in its clone of `repo`, at the
    branch and commit this computer pushed, or in no repository. Returns the host's
    answer, {command, folder, launch}."""
    address = host()
    if not address:
        raise SessionError(f"{HOST_ENV} is not set: this computer has no session host")
    if skill not in SKILLS:
        raise SessionError(f"unknown skill {skill!r}; one of {', '.join(SKILLS)}")
    if not repo and skill != "view-concept":
        raise SessionError(f"{skill} works in a repository: pass --repo")
    body = {"skill": skill, "request": request, "transcript": transcript}
    if repo:
        body |= repo_state(repo)
    req = urllib.request.Request(
        f"{address}/api/launch",
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=HANDOFF_TIMEOUT) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        raw = e.read().decode("utf-8", "replace")
        try:
            detail = json.loads(raw).get("detail") or raw
        except (ValueError, AttributeError):
            detail = raw
        raise SessionError(f"the session host refused ({e.code}): {detail}") from e
    except (OSError, ValueError) as e:
        raise SessionError(f"could not reach the session host at {address}: {e}") from e


# ---- pending launches ----


def _now() -> datetime:
    return datetime.now(UTC)


def add_pending(folder: str, request: str, skill: str, path: Path | None = None) -> dict[str, Any]:
    """Record a launch just started in `folder`: {id, project, request, skill, at}. A
    launch with no repository takes "" for folder, and has no project."""
    path = path or LAUNCHES
    entry = {
        "id": uuid.uuid4().hex[:12],
        "project": project_of(str(Path(folder).expanduser().resolve())) if folder else "",
        "request": request.strip(),
        "skill": skill,
        "at": _now().isoformat(timespec="milliseconds"),
    }
    with _LOCK:
        launches = _read_json(path, [])
        launches.append(entry)
        _write_json(path, launches)
    return entry


def remove_pending(lid: str, path: Path | None = None) -> None:
    path = path or LAUNCHES
    with _LOCK:
        launches = _read_json(path, [])
        _write_json(path, [x for x in launches if x.get("id") != lid])


def _gives_way(launch: dict[str, Any], session: dict[str, Any]) -> bool:
    """Whether `session` is the one `launch` started: created after it, in its project. A
    view-concept launch may make an explanation with no repository, hence no project."""
    if str(session.get("created_at", "")) <= str(launch.get("at", "")):
        return False
    if session.get("project") == launch.get("project"):
        return True
    return launch.get("skill") == "view-concept" and not session.get("project")


def pending(sessions: list[dict[str, Any]], path: Path | None = None) -> list[dict[str, Any]]:
    """The pending launches no session took the place of yet, oldest first. A launch gives
    way to the first session created in its project after it (each session to one launch,
    the oldest); those that gave way leave the file."""
    path = path or LAUNCHES
    with _LOCK:
        launches = sorted(_read_json(path, []), key=lambda x: str(x.get("at", "")))
        taken: set[str] = set()
        left = []
        for launch in launches:
            hit = next(
                (
                    s
                    for s in sorted(sessions, key=lambda s: str(s.get("created_at", "")))
                    if s["slug"] not in taken and _gives_way(launch, s)
                ),
                None,
            )
            if hit:
                taken.add(hit["slug"])
            else:
                left.append(launch)
        if len(left) != len(launches):
            _write_json(path, left)
    return left
