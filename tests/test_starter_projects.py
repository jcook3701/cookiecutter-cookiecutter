# test_starter_projects.py for cookiecutter-cookiecutter
#
# SPDX-FileCopyrightText: Copyright (c) 2025-2026, Jared W. Cook
# SPDX-License-Identifier: AGPL-3.0-or-later
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as
# published by the Free Software Foundation, either version 3 of the
# License, or (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU Affero General Public License for more details.
#
# You should have received a copy of the GNU Affero General Public License
# along with this program.  If not, see <https://www.gnu.org/licenses/>.

"""Verify that second-stage projects contain the selected, usable scaffold."""

import json
import subprocess
import tomllib
from pathlib import Path

import pytest

from starter_fixture import bake_generator, bake_starter


@pytest.fixture(scope="module")
def starter_generator(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Bake one generator in CI mode without external tool installation."""
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("CI", "true")
        return bake_generator(tmp_path_factory.mktemp("starter-generator"))


@pytest.mark.parametrize(
    "case",
    [
        ("python", "src/demo_project/__init__.py", "pytest-run"),
        ("c/c++", "CMakeLists.txt", "ctest-run"),
        ("typescript", "package.json", "npm-test"),
        ("ruby", "Gemfile", "rspec-test"),
        ("rust", "Cargo.toml", "cargo-build"),
        ("ansible", "galaxy.yml", "galaxy-build"),
        ("ros2", "src/demo_project/package.xml", "colcon-build"),
        ("documentation", "docs/index.md", "help"),
        ("cookiecutter", "cookiecutter.json", "cookiecutter-render"),
    ],
)
def test_starter_projects(
    starter_generator: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    case: tuple[str, str, str],
) -> None:
    """CI renders real manifests and registry recipes, but never runs setup."""
    monkeypatch.setenv("CI", "true")
    kind, manifest, target = case
    project = bake_starter(starter_generator, tmp_path, kind)
    assert (project / manifest).is_file()
    assert (project / "LICENSE.md").is_file()
    assert (project / "STARTER.md").is_file()
    assert not (project / ".git").exists()
    assert not (project / ".venv").exists()
    assert not (project / "Dockerfile").exists()
    with (project / "pyproject.toml").open("rb") as stream:
        assert tomllib.load(stream)["project"]["name"] == "demo-project"
    result = subprocess.run(
        ["make", "-n", target],
        cwd=project,
        check=True,
        capture_output=True,
        text=True,
    )
    assert not result.stderr
    if kind == "c/c++":
        assert "cmake --build" in result.stdout
    if kind != "cookiecutter":
        assert "cookiecutter-render:" not in (project / "Makefile").read_text()


def test_explicit_tool_choices(
    starter_generator: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An explicit false overrides automatic tool selection."""
    monkeypatch.setenv("CI", "true")
    project = bake_starter(
        starter_generator,
        tmp_path,
        "c/c++",
        __gcc={"cmake": False, "ctest": True},
        __tools={"docker": True, "podman": True},
    )
    makefile = (project / "Makefile").read_text()
    assert "cmake-build:" not in makefile
    assert "ctest-run:" in makefile
    assert "docker-build:" in makefile
    assert "podman-build:" in makefile
    assert (project / "Dockerfile").is_file()
    context = json.loads((project / "docs/cookiecutter_input.json").read_text())
    assert context["__gcc"]["cmake"] is False
    assert context["__gcc"]["ctest"] is True
    for engine in ("docker", "podman"):
        result = subprocess.run(
            ["make", "-n", f"{engine}-run", "CONTAINER_RUN_ARGS=--rm"],
            cwd=project,
            check=True,
            capture_output=True,
            text=True,
        )
        assert f"{engine} run --rm " in result.stdout
        assert "--rm -it" not in result.stdout
