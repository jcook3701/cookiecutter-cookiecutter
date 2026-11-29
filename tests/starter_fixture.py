# starter_fixture.py for cookiecutter-cookiecutter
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

"""Create disposable starter projects for regression and toolchain tests."""

import argparse
from pathlib import Path
from typing import Any

from cookiecutter.main import cookiecutter

KINDS = (
    "python",
    "c/c++",
    "typescript",
    "ruby",
    "rust",
    "ansible",
    "ros2",
    "documentation",
    "cookiecutter",
)
NO_SETUP = {
    "add_github_docs": False,
    "add_sphinx_docs": False,
    "_hooks": {
        "post_gen_make_cmds": dict.fromkeys(
            (
                "python-install",
                "venv-create",
                "pip-install",
                "git-init",
                "pre-commit-init",
                "changelog",
                "build-docs",
            ),
            False,
        )
    },
}


def bake_generator(output: Path) -> Path:
    """Generate the generic child template without installing or initializing Git."""
    return Path(
        cookiecutter(
            str(Path(__file__).resolve().parents[1]),
            no_input=True,
            output_dir=str(output),
            extra_context={**NO_SETUP, "project_name": "starter-generator"},
        )
    )


def bake_starter(generator: Path, output: Path, kind: str, **overrides: Any) -> Path:
    """Render the actual project from the generated child template."""
    return Path(
        cookiecutter(
            str(generator),
            no_input=True,
            output_dir=str(output),
            extra_context={
                **NO_SETUP,
                "project_name": "demo-project",
                "template_type": kind,
                **overrides,
            },
        )
    )


def main() -> None:
    """Generate an integration fixture in a private output directory."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("kind", choices=KINDS)
    parser.add_argument("output", type=Path)
    parser.add_argument("--containers", action="store_true")
    args = parser.parse_args()
    generator = bake_generator(args.output / "generator")
    project = bake_starter(
        generator,
        args.output / "project",
        args.kind,
        __tools={"docker": args.containers, "podman": args.containers},
    )
    print(project)


if __name__ == "__main__":
    main()
