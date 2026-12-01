# Release preparation

The shared release cycle separates version planning, packaging and publication.
Neither a version calculation nor a push to main authorizes publication.

## Calculate the next version

Use the full commit ID of a verified published baseline and its actual
published version. Do not infer publication from a tag alone. Fetch full Git
history before planning. Set `RELEASE_BASELINE` and `PUBLISHED_VERSION` to the
verified values, then run `make release-plan`.

The plan reports the exact source commit, version-bearing files, highest
Conventional Commit impact, proposed version, and nonconventional subjects
requiring review. Breaking changes take precedence over features, fixes and
performance improvements. Documentation and CI changes alone do not bump.
An already prepared unpublished version is retained if it satisfies the
calculated minimum. Generator defaults and dependency versions are not release
versions.

The existing `release` target now computes a plan instead of automatically
publishing and bumping. Any proposed version change must be prepared on a
numbered feature branch, reviewed, and integrated through develop and main.
The existing local bump tool is available for reviewed changes; it does not
commit or tag.

## Prepare the source package

Set `RELEASE_OUTPUT` to a new directory and run `make package-source`.
The tool verifies the committed version fields, archives the exact Git commit
rather than local working files, and writes `release.json` and `SHA256SUMS`.
Existing output directories are not overwritten. Unsafe paths, submodules,
credential-file names and external symlinks are rejected.

The Release Preparation workflow automatically preserves a source candidate
for each main commit. It has read-only repository permissions and no tag,
GitHub Release or registry publishing action. The optional manual dispatch
also calculates a version plan when both baseline inputs are provided.

## Publication

Source candidates are not public releases. The shared publishing stage and
ecosystem-specific package adapters must be reconciled separately before
activation. Publish only an approved exact production commit/version after
CI and CLA, verify artifact provenance and checksums, and never replace an
existing version with different content. Browser store review and activation
remain separate. No existing version is bumped by adding this workflow.

## Guarded GitHub Release publication

After the production promotion and required main CI have passed, select the
successful Release Preparation run for that exact main commit. Verify its
complete `release.json` SHA-256 and obtain explicit release approval. Dispatch
`release-publish.yml` on main with the exact version, commit, artifact run ID,
candidate manifest SHA-256, and confirmation `PUBLISH GITHUB RELEASE`.

The first job verifies the approved candidate with read-only permissions.
The publishing job repeats those checks, then creates a draft, verifies the
uploaded assets and publishes it. It verifies the resulting tag and assets.
Existing exact releases are left unchanged; mismatched tags, assets and
existing drafts stop the operation. Failed or ambiguous writes require
inspection rather than automatic retries. The workflow does not push source
commits, bump versions, publish to package registries, or activate stores.

The committed `release-policy.json` lists required promotion checks and
production workflows. Each downstream repository must reconcile this policy
with its actual CI and package adapter before publication is enabled. Generic
starter projects include the helper but not the publishing workflow until
their required CI is configured. The obsolete local `git-release` recipe
fails closed and directs maintainers to the guarded workflow.

The automatic main packaging stage remains read-only; publication requires
the explicit dispatch above. Automatic publication on main is not enabled
by this change.

## Prepare the next version for review

On a clean numbered feature branch, with the project's Python development
environment installed, set the verified baseline and published version as
above. Set `RELEASE_OUTPUT` to a new directory outside the repository and run
`make release-prepare`.

The tool exports `plan.json`, `version.patch`, and proposed
`release-notes.md`. It runs the existing bump tool in a temporary directory,
requires exact coverage of the supported version fields, rejects ambiguous
selectors or unexpected changes, and checks the patch against the clean
checkout. It never applies the patch, commits, tags, or publishes.

Review the plan and patch, then integrate the approved version changes using
the normal numbered feature branch. The existing changelog hook remains in
place; reconcile its generated changelog with the proposed notes before
release approval. An initial release without a verified published baseline
requires explicit version selection. Projects without a reconciled bump
configuration must configure their package adapter first.

## Complete package-set approval

The candidate manifest records the exact commit, version, adapter and every
approved asset's name, size and SHA-256. The publication input is the hash
of the entire canonical `release.json` file, not the hash of one archive.
The publisher derives the permitted asset set from the committed
`candidate_adapter` policy, independently verifies each asset and checks the
manifest and checksum file. Any extra, missing, modified or mismatched asset
fails closed. Candidates generated with the earlier single-archive schema
must be regenerated on the new protected main before approval.

The parent uses the source adapter. The shared verifier also supports WXT
browser ZIPs with an explicitly configured package name and targets (Chrome,
sources, and optionally Firefox). No downstream adapter is enabled or
published by this change. Browser packaging must retain locked dependency
installation and required tests; store submission and activation remain
separate. Python and Galaxy archive validation is also available, but their build and publication workflows must be reconciled separately.

## Seal ecosystem package outputs

Projects configure the committed package adapter in release-policy.json.
The Python adapter accepts a named pure-Python wheel and source distribution;
the Galaxy adapter accepts one named namespace and collection archive.
The verifier checks embedded package identity and version, safe member paths,
and the complete wheel RECORD or collection file manifest. Platform-specific
wheels are not yet supported.

After building on the exact checked-out commit, use
`python scripts/release_plan.py --current-version VERSION --seal-dir DIRECTORY`
to verify and seal the explicitly allowed package files. The command requires
the committed package policy and version metadata and rejects changes to
tracked source files. Browser projects use package and lockfile versions;
an existing source manifest must agree, but a Makefile need not duplicate
the version. Sealing never builds, applies a version update, creates a tag,
or publishes to any registry.

Existing Galaxy and browser-store publication safeguards remain unchanged.
Downstream workflows must build in a clean environment, use their required
CI gates, and adopt the manifest contract before enabling publication.

For Python adapters that maintain `docs/sphinx/conf.py`, the independent
literal `release` field must match package metadata. The verifier parses
the configuration without executing it. Nonliteral or ambiguous Python
release declarations fail closed. The version preparation tool also checks
the proposed patch using the committed adapter; independent documentation
versions must be covered by the exact bump configuration. Galaxy projects
whose documentation derives its version from collection metadata do not
need a duplicate literal Sphinx release.
