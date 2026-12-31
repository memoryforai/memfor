"""Small git repositories for tests that run the loop or one of its steps."""
import os
import subprocess


def git_env():
    """The caller's environment without its git variables and git settings."""
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update({"GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"})
    return env


def git(tree, *args):
    """Run git in `tree` and return what it printed. A failure raises."""
    return subprocess.run(
        ["git", "-C", tree, "-c", "user.name=t", "-c", "user.email=t@example.com"]
        + list(args),
        env=git_env(), check=True, encoding="utf-8",
        stdout=subprocess.PIPE, stderr=subprocess.PIPE).stdout


def clean_checkout_env(parent):
    """GIT_DIR / GIT_WORK_TREE of a new, clean repository under `parent`.

    A loop test runs from this checkout, whose own uncommitted package files would
    start the review gate. With these two variables git answers for a clean folder.
    The other three could be left over in the caller's shell and change the gate.
    """
    tree = os.path.join(parent, "clean-checkout")
    os.makedirs(tree)
    git(tree, "init", "-q")
    git(tree, "commit", "-q", "--allow-empty", "--no-gpg-sign", "-m", "seed")
    return {"GIT_DIR": os.path.join(tree, ".git"), "GIT_WORK_TREE": tree,
            "AGENTWARE_REVIEW_DIFF_FILES_OVERRIDE": "",
            "AGENTWARE_REVIEW_DIFF_RANGE": "",
            "AGENTWARE_SKIP_ADVERSARIAL_REVIEW": ""}
