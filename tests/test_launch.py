import subprocess

import pytest

from view_concept import launch
from view_concept.store import SessionError


def test_command_quotes_the_request_for_the_shell():
    line = launch.command("triage-code", "triage `src/` ; it's messy")
    assert line == ("claude --permission-mode auto '/triage-code triage `src/` ; it'\"'\"'s messy'")


def test_command_needs_a_known_skill_and_a_request():
    with pytest.raises(SessionError):
        launch.command("explain", "x")
    with pytest.raises(SessionError):
        launch.command("build-feature", "  ")


def test_command_refuses_a_worktree_for_a_skill_that_makes_its_own():
    assert " -w review " in launch.command("build-feature", "x", worktree="review")
    with pytest.raises(SessionError):
        launch.command("review-docs", "x", worktree="docs")
    assert " -w " not in launch.command("review-docs", "x")


def test_open_terminal_needs_a_folder(tmp_path):
    with pytest.raises(SessionError):
        launch.open_terminal(str(tmp_path / "missing"), "claude")


def test_a_view_concept_launch_gives_way_to_a_session_with_no_project(tmp_path):
    path = tmp_path / "launches.json"
    launch.add_pending(str(tmp_path), "explain the gate", "view-concept", path)
    review = launch.add_pending(str(tmp_path), "review", "build-feature", path)
    rows = [{"slug": "loose", "project": None, "created_at": "9999"}]
    # The session with no project takes the view-concept launch's place, not the review's.
    assert [x["id"] for x in launch.pending(rows, path)] == [review["id"]]


def test_a_docs_review_can_be_launched():
    assert "review-docs" in launch.SKILLS and launch.SKILLS[0] == "build-feature"
    assert launch.command("review-docs", "the install docs").endswith(
        "'/review-docs the install docs'"
    )


def test_a_handed_off_request_ends_with_its_transcript(tmp_path):
    path = launch.save_transcript("## User\n\nexplain the gate", tmp_path / "launches")
    assert path.read_text() == "## User\n\nexplain the gate"
    line = launch.command("view-concept", "the gate", transcript=path)
    assert line.endswith(f"'/view-concept the gate [request transcript: {path}]'")


def test_a_launch_with_no_repository_has_no_project(tmp_path):
    path = tmp_path / "launches.json"
    assert launch.add_pending("", "explain the gate", "view-concept", path)["project"] == ""


def test_open_terminal_types_the_line_in_a_tmux_window(tmp_path, monkeypatch):
    calls = []

    def tmux(*args):
        calls.append(args)
        if args[0] == "has-session":
            raise SessionError("no session")
        return "%7"

    monkeypatch.setattr(launch.sys, "platform", "linux")
    monkeypatch.setattr(launch, "_tmux", tmux)
    monkeypatch.setenv("VIEW_CONCEPT_TMUX", "agents")
    launch.open_terminal(str(tmp_path), "claude '/view-concept x'")
    # No session yet: it is created with the window, in the folder.
    assert calls[1][:4] == ("new-session", "-d", "-s", "agents")
    assert calls[1][calls[1].index("-c") + 1] == str(tmp_path)
    assert calls[2:] == [
        ("send-keys", "-t", "%7", "-l", "claude '/view-concept x'"),
        ("send-keys", "-t", "%7", "Enter"),
    ]


def test_repo_key_is_the_same_for_every_address_of_a_repository():
    keys = {
        launch.repo_key(x)
        for x in (
            "git@github.com:Me/shop.git",
            "https://github.com/me/shop",
            "git@gh-shop:Me/shop.git\n",
            "ssh://git@github.com/me/shop.git/",
        )
    }
    assert keys == {"me/shop"}


def git(folder, *args):
    done = subprocess.run(
        ["git", "-C", str(folder), "-c", "user.name=t", "-c", "user.email=t@t", *args],
        capture_output=True,
        text=True,
    )
    assert done.returncode == 0, done.stderr
    return done.stdout.strip()


@pytest.fixture
def repos(tmp_path):
    """A remote, the computer's clone of it and the host's, under the host's projects
    folder: (computer, host projects folder, host clone)."""
    remote = tmp_path / "me" / "shop.git"
    remote.mkdir(parents=True)
    git(remote, "init", "--bare", "-b", "main")
    computer = tmp_path / "computer"
    git(tmp_path, "clone", str(remote), str(computer))
    (computer / "a.txt").write_text("a")
    git(computer, "add", "a.txt")
    git(computer, "commit", "-m", "a")
    git(computer, "push", "-u", "origin", "HEAD:main")
    projects = tmp_path / "code"
    projects.mkdir()
    git(tmp_path, "clone", str(remote), str(projects / "shop"))
    return computer, projects, projects / "shop"


def test_repo_state_refuses_what_the_host_could_not_fetch(repos):
    computer, _, _ = repos
    state = launch.repo_state(str(computer))
    assert state["branch"] == "main" and state["commit"] == git(computer, "rev-parse", "HEAD")
    assert launch.repo_key(state["remote"]) == "me/shop"
    (computer / "new.txt").write_text("x")
    with pytest.raises(SessionError, match="uncommitted"):
        launch.repo_state(str(computer))
    git(computer, "add", "new.txt")
    git(computer, "commit", "-m", "new")
    with pytest.raises(SessionError, match="git push origin main"):
        launch.repo_state(str(computer))
    git(computer, "checkout", "-b", "feat/x")
    with pytest.raises(SessionError, match="not on the remote"):
        launch.repo_state(str(computer))
    git(computer, "push", "-u", "origin", "feat/x")
    assert launch.repo_state(str(computer))["branch"] == "feat/x"


def test_repo_state_lists_every_problem_at_once(repos):
    computer, _, _ = repos
    git(computer, "checkout", "-b", "feat/x")
    (computer / "new.txt").write_text("x")
    with pytest.raises(SessionError) as e:
        launch.repo_state(str(computer))
    assert "uncommitted" in str(e.value) and "not on the remote" in str(e.value)


def test_a_branch_that_follows_a_remote_branch_of_another_name_is_pushed(repos):
    computer, _, _ = repos
    git(computer, "checkout", "-b", "local-name")
    (computer / "x.txt").write_text("x")
    git(computer, "add", "x.txt")
    git(computer, "commit", "-m", "x")
    git(computer, "push", "-u", "origin", "HEAD:remote-name")
    assert launch.repo_state(str(computer))["branch"] == "remote-name"


def test_a_rebased_branch_is_told_to_go_up_under_a_new_name(repos):
    computer, _, _ = repos
    git(computer, "checkout", "-b", "feat")
    (computer / "x.txt").write_text("x")
    git(computer, "add", "x.txt")
    git(computer, "commit", "-m", "x")
    git(computer, "push", "-u", "origin", "feat")
    git(computer, "commit", "--amend", "-m", "x again")
    with pytest.raises(SessionError, match="diverged") as e:
        launch.repo_state(str(computer))
    assert "git push -u origin HEAD:feat-2" in str(e.value)
    git(computer, "push", "-u", "origin", "HEAD:feat-2")
    assert launch.repo_state(str(computer))["branch"] == "feat-2"


def test_the_host_finds_its_clone_by_the_remote(repos, tmp_path):
    _, projects, clone = repos
    assert launch.find_clone("git@github.com:Me/shop.git", [projects]) == clone
    assert launch.find_clone("git@github.com:me/other.git", [projects]) is None


def test_an_ssh_address_has_a_github_https_address():
    ssh = ("git@github.com:Me/shop.git", "ssh://git@github.com/Me/shop.git", "git@gh-shop:Me/shop")
    for x in ssh:
        assert launch.https_address(x) == "https://github.com/Me/shop.git"
    assert launch.https_address("https://github.com/Me/shop.git") == ""
    assert launch.https_address("/srv/git/shop.git") == ""


def test_the_host_clones_a_repository_it_has_no_clone_of(repos, tmp_path):
    remote = tmp_path / "me" / "shop.git"
    projects = tmp_path / "elsewhere"
    clone = launch.clone_for(str(remote), [projects])
    assert clone == projects / "shop" and (clone / "a.txt").exists()
    assert launch.clone_for(str(remote), [projects]) == clone
    with pytest.raises(SessionError, match="git clone"):
        launch.clone_for(str(tmp_path / "me" / "gone.git"), [projects])


def test_checkout_moves_the_checked_out_branch_to_the_pushed_commit(repos):
    computer, _, clone = repos
    (computer / "b.txt").write_text("b")
    git(computer, "add", "b.txt")
    git(computer, "commit", "-m", "b")
    commit = git(computer, "rev-parse", "HEAD")
    # Not pushed yet: the remote branch is not at that commit.
    with pytest.raises(SessionError, match="push it first"):
        launch.checkout(clone, "main", commit)
    git(computer, "push")
    (clone / "local.txt").write_text("x")
    with pytest.raises(SessionError, match="uncommitted changes"):
        launch.checkout(clone, "main", commit)
    (clone / "local.txt").unlink()
    assert launch.checkout(clone, "main", commit) == clone
    assert git(clone, "rev-parse", "HEAD") == commit


def test_checkout_makes_a_worktree_for_a_branch_the_host_has_not_checked_out(repos):
    computer, _, clone = repos
    git(computer, "checkout", "-b", "feat/x")
    (computer / "x.txt").write_text("x")
    git(computer, "add", "x.txt")
    git(computer, "commit", "-m", "x")
    git(computer, "push", "-u", "origin", "feat/x")
    commit = git(computer, "rev-parse", "HEAD")
    folder = launch.checkout(clone, "feat/x", commit)
    assert folder == clone / ".claude" / "worktrees" / "feat-x"
    assert git(folder, "rev-parse", "HEAD") == commit
    assert git(folder, "rev-parse", "--abbrev-ref", "HEAD") == "feat/x"
    # A second handoff of the same branch reuses the worktree.
    assert launch.checkout(clone, "feat/x", commit) == folder


def test_handoff_needs_a_host_and_a_repo_for_a_code_skill(monkeypatch):
    monkeypatch.delenv("VIEW_CONCEPT_HOST", raising=False)
    with pytest.raises(SessionError, match="VIEW_CONCEPT_HOST"):
        launch.handoff("view-concept", "x")
    monkeypatch.setenv("VIEW_CONCEPT_HOST", "https://host.example:8444/")
    assert launch.host() == "https://host.example:8444"
    with pytest.raises(SessionError, match="--repo"):
        launch.handoff("build-feature", "x")


def test_resume_starts_the_skill_on_the_session(tmp_path, monkeypatch):
    line = launch.resume_command("build-feature", "tailnet-gate")
    assert line == "claude --permission-mode auto '/build-feature resume the session tailnet-gate'"
    with pytest.raises(SessionError):
        launch.resume_command("explain", "x")
    monkeypatch.setattr(launch, "WORKDIR", tmp_path / "workdir")
    # A session with no repository runs in the work folder; a repository must be here.
    assert launch.resume_folder("") == str(tmp_path / "workdir")
    assert launch.resume_folder(str(tmp_path)) == str(tmp_path)
    with pytest.raises(SessionError, match="not on this machine"):
        launch.resume_folder("/Users/someone/code/shop")
