"""Build the lab's ApplicationSet targets against the adjacent base working tree."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT.parent / "ocp-config-base"
REMOTE = "https://github.com/Oscarlind/ocp-config-base.git"
PATTERN = "clusters/*/*/*/*/*/*/kustomization.yaml"


def snapshot(directory):
    # A GitHub PR checkout can have a detached HEAD. Always expose it as main
    # in the temporary repo. Include local changes for the same developer loop.
    shutil.copytree(BASE, directory, symlinks=True, ignore=shutil.ignore_patterns(".git"))
    for args in [
        ["init", "-q", "-b", "main"],
        ["add", "-f", "."],
        ["-c", "user.name=Lab", "-c", "user.email=lab@example.org",
         "-c", "commit.gpgSign=false", "commit", "-qm", "Validation snapshot", "--allow-empty"],
    ]:
        subprocess.run(["git", *args], cwd=directory, check=True)
    # Scope the URL rewrite to Kustomize and its Git children only.
    return dict(os.environ, GIT_CONFIG_COUNT="1",
                GIT_CONFIG_KEY_0=f"url.{directory.as_uri()}.insteadOf",
                GIT_CONFIG_VALUE_0=REMOTE, GIT_ALLOW_PROTOCOL="file",
                GIT_TERMINAL_PROMPT="0")


def validate(target, env):
    try:
        result = subprocess.run(["kustomize", "build", str(target)], cwd=ROOT,
                                env=env, capture_output=True, text=True, timeout=90)
    except subprocess.TimeoutExpired:
        return "build exceeded 90 seconds"
    if result.returncode:
        return result.stderr.strip() or f"build exited with {result.returncode}"
    if not result.stdout.strip():
        return "empty render"
    if "patch_me" in result.stdout.lower():
        return "unresolved PATCH_ME in rendered output"
    return None


def main():
    if not BASE.is_dir():
        sys.exit(f"Missing sibling directory {BASE}")
    print("Kustomize", subprocess.check_output(["kustomize", "version"], text=True).strip())
    targets = sorted(p.parent.relative_to(ROOT) for p in ROOT.glob(PATTERN)
                     if "00-overrides" not in p.relative_to(ROOT).parts)
    if not targets:
        sys.exit(f"No targets found for {PATTERN}")
    failures = 0
    with tempfile.TemporaryDirectory() as tmp:
        env = snapshot(Path(tmp).resolve() / "base")
        for path in targets:
            group = "operator" if "operator-policies" in path.parts else "config"
            error = validate(path, env)
            if error:
                failures += 1
                print(f"FAIL [{group}] {path}\n  {error}")
            else:
                print(f"PASS [{group}] {path}")
    print(f"Targets: {len(targets)} | Passed: {len(targets)-failures} | Failed: {failures}")
    return int(failures > 0)


if __name__ == "__main__":
    sys.exit(main())
