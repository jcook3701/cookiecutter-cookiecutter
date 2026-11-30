# {{ site.title }}

[![License](https://img.shields.io/github/license/{{ site.github_username }}{{ site.baseurl }})](LICENSE.md)

**Author:** {{ site.author }}  
**Version:** {{ site.version }}  

## Overview

{{ site.description }}  

**Utilizes:**  
The **{{ site.title }}** depends on the following repositories for its documentation and sub-features.  
* [Github docs](https://github.com/cookscodeinc/github-docs-cookiecutter) cookiecutter template generation.
* [Nutri-Matic](https://github.com/jcook3701/nutri-matic) cookiecutter utilities for streamlining development and utilization of Cookiecutter templates.
<!-- * [Sphinx docs](https://github.com/cookscodeinc/sphinx-cookiecutter) template generation. -->

**Maintains:**  
The **{{ site.title }}** is used to maintain the build and ci/cd structure for the following projects.  
* [github-docs-cookiecutter](https://github.com/cookscodeinc/github-docs-cookiecutter) Github docs cookiecutter template generation.
* [sphinx-cookiecutter](https://github.com/cookscodeinc/sphinx-cookiecutter) sphinx cookiecutter template generation.
* [ansible-galaxy-cookiecutter](https://github.com/cookscodeinc/ansible-galaxy-cookiecutter) Ansible Galaxy cookiecutter template + integration with Github docs cookiecutter template generation.
* [python3-cookiecutter](https://github.com/cookscodeinc/python3-cookiecutter) Python3 cookiecutter template project + Github docs cookiecutter template generation + Sphinx docs cookiecutter template generation.
<!-- * [typescript-cookiecutter](https://github.com/jcook3701/typescript-cookiecutter) Typescript cookiecutter template project + Github docs cookiecutter template generation.  -->

***

**CI/CD Check List:**

* ![dependency-check](https://github.com/cookscodeinc/cookiecutter-cookiecutter/actions/workflows/dependency-check.yml/badge.svg)
* ![format-check](https://github.com/cookscodeinc/cookiecutter-cookiecutter/actions/workflows/format-check.yml/badge.svg)
* ![lint-check](https://github.com/cookscodeinc/cookiecutter-cookiecutter/actions/workflows/lint-check.yml/badge.svg)
* ![security-audit](https://github.com/cookscodeinc/cookiecutter-cookiecutter/actions/workflows/security-audit.yml/badge.svg)
* ![spellcheck](https://github.com/cookscodeinc/cookiecutter-cookiecutter/actions/workflows/spellcheck.yml/badge.svg)
* ![tests](https://github.com/cookscodeinc/cookiecutter-cookiecutter/actions/workflows/tests.yml/badge.svg)
* ![typecheck](https://github.com/cookscodeinc/cookiecutter-cookiecutter/actions/workflows/typecheck.yml/badge.svg)

***

## Usage Examples

**Example 1:** Pull from main branch.  
**Note:** [Nutri-Matic](https://github.com/jcook3701/nutri-matic) is needed in active python environment.  

```shell
$ cookiecutter git@github.com:cookscodeinc/cookiecutter-cookiecutter.git \
    --no-input \
    project_name="test-project" \
    description="Cookiecutter test project."
```

**Example 2:** Pull from develop branch.  

```shell
$ cookiecutter git@github.com:cookscodeinc/cookiecutter-cookiecutter.git \
    --checkout develop \
     --no-input \
    project_name="test-project" \
    description="Cookiecutter test project."
```

**Note:** replace ```test-project``` or any of the other variables with real context configuration variables.  

***

## Getting Started

* [Requirements]({{ site.github_io_url }}/manual/setup-guide/requirements)
* [Installation guide]({{ site.github_io_url }}/manual/introduction/installation-guide)  

## Documentation

The {{ site.title }} documentation is available at [docs]({{ site.github_io_url }}).  

## Contributing

If you're interested in contributing to the {{ site.title }} project:  
* Start by reading the [contributing guide]({{ site.github_io_url }}/manual/developer-resources/contribute).  
* Learn how to setup your local environment, in our [developer guide]({{ site.github_io_url }}/manual/contribute/developer-guide).  
* Look through our [style guide]({{ site.github_io_url }}/manual/contribute/style-guides/index).  

***

## Authors Notes
1. This code is currently intended to work with cookiecutter (v2.6+) from PyPi repositories.

## License

{{ site.copyright }}  

This project is licensed under the **{{ site.license }} License**.  
See the [LICENSE]({{ site.repo_blob }}/LICENSE.md) file for the full license text.  

SPDX-License-Identifier: {{ site.license }}

<!--
### Helpful Emojis:

📡🐋🛢️🚢 🦊💼 👨🏼‍💻🚧 📌 🌱🌳 ⏳🔑 🔫⌚ 🧼🧽 🔌💉

--->

## Local development

With Docker and the Compose plugin installed, run from the repository root:

```bash
make -C docs/jekyll run
```

Open [http://localhost:4000/cookiecutter-cookiecutter/](http://localhost:4000/cookiecutter-cookiecutter/).
The preview uses Ruby 3.3 in a container, mounts the site source read-only,
and reloads the browser when files change. No host Ruby is required.
The container uses your local user and group IDs to read private checkouts
without changing file permissions.
The first image build installs the gems; the pinned remote theme requires
network access. Existing Gemfile.lock dependencies are preserved. For a
new site without a lockfile, gems are resolved inside the image.

Press Ctrl+C to stop the server, or use `make -C docs/jekyll stop` to remove its container
and network. Stop one preview before starting another on the same ports.
For native development with Ruby 3.3, use `make -C docs/jekyll ruby-install` and
`make -C docs/jekyll jekyll-serve`.
