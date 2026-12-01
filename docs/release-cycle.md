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
