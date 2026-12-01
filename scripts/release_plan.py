# SPDX-FileCopyrightText: Copyright (c) 2026, Jared W. Cook
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Calculate a release plan without changing files, tags, branches or remotes."""

import argparse
import hashlib
import json
import posixpath
import re
import subprocess
import tomllib
import zipfile
from collections.abc import Callable
from pathlib import Path

VERSION = re.compile(r"(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)")
COMMIT = re.compile(r"^[a-z]+(?:\([^\n()]+\))?(!)?: .+")
BREAKING = re.compile(r"^BREAKING(?: CHANGE|-CHANGE):\s*\S", re.MULTILINE)
LEVELS = ("none", "patch", "minor", "major")


def parse_version(value: str) -> tuple[int, int, int]:
    """Accept only stable semantic versions."""
    match = VERSION.fullmatch(value)
    if not match:
        raise ValueError(f"Invalid stable version: {value}")
    return int(match[1]), int(match[2]), int(match[3])


def severity(message: str) -> int:
    """Classify a Conventional Commit; unrelated maintenance does not bump."""
    subject = message.splitlines()[0] if message else ""
    match = COMMIT.fullmatch(subject)
    if BREAKING.search(message) or (match and match[1]):
        return 3
    if match and subject.startswith(("feat:", "feat(")):
        return 2
    if match and subject.startswith(("fix:", "fix(", "perf:", "perf(")):
        return 1
    return 0


def bumped(version: tuple[int, int, int], level: int) -> tuple[int, int, int]:
    """Apply the highest required change to the published version."""
    major, minor, patch = version
    return (
        (major, minor, patch),
        (major, minor, patch + 1),
        (major, minor + 1, 0),
        (major + 1, 0, 0),
    )[level]


def git(root: Path, *args: str) -> str:
    """Read local repository history only."""
    return subprocess.check_output(["git", "-C", str(root), *args], text=True).strip()


def verify_versions(root: Path, head: str, expected: str) -> dict[str, str]:
    """Check known project version fields in the exact committed snapshot.

    Generator defaults in cookiecutter.json and dependency versions are
    deliberately not project release versions.
    """
    paths = set(git(root, "ls-tree", "-r", "--name-only", head).splitlines())
    return verify_version_fields(
        paths, lambda path: git(root, "show", f"{head}:{path}"), expected
    )


def verify_version_fields(
    paths: set[str], content: Callable[[str], str], expected: str
) -> dict[str, str]:
    """Validate version metadata using an explicit snapshot reader."""
    values: dict[str, str] = {}

    def add(label: str, value: object) -> None:
        if not isinstance(value, str) or value != expected:
            raise ValueError(
                f"Version mismatch: {label} (expected {expected}, found {value})"
            )
        values[label] = value

    if "pyproject.toml" in paths:
        data = tomllib.loads(content("pyproject.toml"))
        add("pyproject.toml:project.version", data.get("project", {}).get("version"))
        bump = data.get("tool", {}).get("bumpversion")
        if bump is not None:
            add(
                "pyproject.toml:tool.bumpversion.current_version",
                bump.get("current_version"),
            )
    for name in ("package.json", "package-lock.json", "docs/cookiecutter_input.json"):
        if name in paths:
            data = json.loads(content(name))
            add(f"{name}:version", data.get("version"))
            if name == "package-lock.json" and "packages" in data:
                add(
                    f"{name}:packages.root.version",
                    data["packages"].get("", {}).get("version"),
                )
    if "Cargo.toml" in paths:
        add(
            "Cargo.toml:package.version",
            tomllib.loads(content("Cargo.toml")).get("package", {}).get("version"),
        )
    for name, pattern in (
        ("Makefile", r"""^VERSION\s*[:?]?=\s*["']?([0-9.]+)["']?\s*$"""),
        ("docs/jekyll/Makefile", r"""^VERSION\s*[:?]?=\s*["']?([0-9.]+)["']?\s*$"""),
        ("docs/jekyll/_config.yml", r"""^version:\s*["']?([0-9.]+)["']?\s*$"""),
        ("galaxy.yml", r"""^version:\s*["']?([0-9.]+)["']?\s*$"""),
    ):
        if name in paths:
            matches = re.findall(pattern, content(name), re.MULTILINE)
            if len(matches) != 1:
                raise ValueError(f"Ambiguous or missing project version in {name}")
            add(f"{name}:version", matches[0])
    if not values:
        raise ValueError("No supported project version fields found")
    return values


def release_plan(
    root: Path, baseline: str, published: str, current: str, target: str = "HEAD"
) -> dict[str, object]:
    """Require an explicit verified baseline; never infer publication from tags."""
    if not re.fullmatch(r"[0-9a-f]{40}", baseline):
        raise ValueError("Baseline must be a full commit ID")
    if git(root, "rev-parse", "--is-shallow-repository") != "false":
        raise ValueError("Complete Git history is required")
    base = git(root, "rev-parse", "--verify", baseline + "^{commit}")
    head = git(root, "rev-parse", "--verify", "--end-of-options", target + "^{commit}")
    if (
        subprocess.run(
            ["git", "-C", str(root), "merge-base", "--is-ancestor", base, head],
            check=False,
        ).returncode
        != 0
    ):
        raise ValueError("Published baseline is not an ancestor of the target")
    old = parse_version(published)
    existing = parse_version(current)
    if existing < old:
        raise ValueError("Source version is older than published version")
    version_files = verify_versions(root, head, current)
    records = git(
        root, "log", "--no-merges", "--format=%H%x00%B%x00", f"{base}..{head}"
    )
    fields = records.split("\x00") if records else []
    changes = []
    level = 0
    for index in range(0, len(fields) - 1, 2):
        commit = fields[index].strip()
        message = fields[index + 1]
        impact = severity(message)
        level = max(level, impact)
        changes.append(
            {
                "commit": commit,
                "subject": message.splitlines()[0] if message else "",
                "impact": LEVELS[impact],
            }
        )
    required = bumped(old, level)
    proposed = max(required, existing)
    return {
        "baseline_commit": base,
        "target_commit": head,
        "published_version": published,
        "current_version": current,
        "impact": LEVELS[level],
        "proposed_version": ".".join(map(str, proposed)),
        "version_change_required": proposed != existing,
        "release_candidate": proposed > old,
        "changes": changes,
        "version_files": version_files,
        "nonconventional_commits": [
            change["commit"]
            for change in changes
            if not COMMIT.fullmatch(change["subject"])
        ],
    }


def package_source(
    root: Path, target: str, version: str, output: Path
) -> dict[str, str]:
    """Create a checksummed source candidate from the exact committed tree."""
    parse_version(version)
    head = git(root, "rev-parse", "--verify", "--end-of-options", target + "^{commit}")
    verify_versions(root, head, version)
    # Package only tracked files. Reject unsafe paths and credential-file names
    # rather than silently dropping them from a release.
    entries = {
        name: metadata.split()[0]
        for metadata, name in (
            entry.split("\t", 1)
            for entry in git(root, "ls-tree", "-rz", head).split("\x00")
            if entry
        )
    }
    for name, mode in entries.items():
        path = Path(name)
        if (
            mode == "160000"
            or path.is_absolute()
            or ".." in path.parts
            or any(part == ".git" or part.startswith(".env") for part in path.parts)
            or path.suffix.lower() in (".pem", ".key", ".p12", ".pfx")
        ):
            raise ValueError(f"Unsupported or unsafe release path: {name}")
        if mode == "120000":
            link = git(root, "show", f"{head}:{name}")
            destination = posixpath.normpath(
                posixpath.join(posixpath.dirname(name), link)
            )
            if posixpath.isabs(link) or entries.get(destination) not in (
                "100644",
                "100755",
            ):
                raise ValueError(f"Unsafe release symlink: {name}")
    if output.exists():
        raise ValueError("Release output must not already exist")
    archive = subprocess.check_output(
        ["git", "-C", str(root), "archive", "--format=zip", head]
    )
    name = f"source-v{version}.zip"
    output.mkdir(parents=True, exist_ok=False)
    path = output / name
    path.write_bytes(archive)
    with zipfile.ZipFile(path) as zipped:
        if zipped.testzip() is not None:
            raise ValueError("Source archive integrity check failed")
    digest = hashlib.sha256(archive).hexdigest()
    manifest = {"commit": head, "version": version, "archive": name, "sha256": digest}
    (output / "release.json").write_text(json.dumps(manifest, indent=2) + "\n")
    (output / "SHA256SUMS").write_text(f"{digest}  {name}\n")
    return manifest


def main() -> None:
    """Print a reviewable JSON plan; never publish or commit."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline")
    parser.add_argument("--published-version")
    parser.add_argument("--current-version", required=True)
    parser.add_argument("--target", default="HEAD")
    parser.add_argument("--package-dir", type=Path)
    args = parser.parse_args()
    try:
        plan: dict[str, object] | dict[str, str]
        if args.package_dir is not None:
            if args.baseline or args.published_version:
                parser.error(
                    "Package creation and release planning are separate operations"
                )
            plan = package_source(
                Path.cwd(), args.target, args.current_version, args.package_dir
            )
        else:
            if not args.baseline or not args.published_version:
                parser.error("Planning requires baseline and published version")
            plan = release_plan(
                Path.cwd(),
                args.baseline,
                args.published_version,
                args.current_version,
                args.target,
            )
    except (ValueError, subprocess.CalledProcessError) as error:
        parser.error(str(error))
    print(json.dumps(plan, indent=2))


if __name__ == "__main__":
    main()
