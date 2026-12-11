# Releasing WWScript

WWScript publishes versioned CLI releases from the `main` branch through
GitHub Actions. The release workflow builds a Python wheel, source archive,
and a ZIP snapshot, then attaches them to a GitHub Release.

## Publish a new version

1. Update the `version` field under `[project]` in `pyproject.toml`.
2. Commit and push that change to `main`.
3. The release workflow reads the version, creates the matching Git tag, builds
   the distribution files, and publishes the GitHub Release automatically.
4. Check the [Actions page](https://github.com/artemkolba321-spec/WWScript/actions)
   and the [Releases page](https://github.com/artemkolba321-spec/WWScript/releases)
   to confirm that the workflow succeeded and the assets are attached.

The version must be a stable semantic version in `MAJOR.MINOR.PATCH` form,
for example `0.2.3`. Do not reuse a version that already has a Git tag or
GitHub Release. A change to `pyproject.toml` must be committed to `main`
to start the automatic release process.

## Release assets

Each release contains:
- a `.whl` Python wheel;
- a `.tar.gz` source distribution;
- a `WWScript-<version>.zip` source snapshot.

The CLI updater installs the wheel when available and otherwise can use the
source archive. It verifies the SHA-256 digest when GitHub provides one.

## Upgrade and downgrade

Both `wws` and `wwp` are installed from the same Python distribution.
Use either command to upgrade the complete toolchain:

```sh
wws upgrade
# or
wwp upgrade
```

To select a specific published release:

```sh
wws downgrade 0.1.0
wws downgrade v0.1.0
# The equivalent wwp commands are also supported.
wwp downgrade 0.1.0
```

Omitting the version opens the interactive release selector. Only stable
releases with an installable `.whl` or `.tar.gz` asset are available to
the updater. These commands update the CLI/toolchain, not project packages;
use `wwp update` to update project dependencies.

## Troubleshooting

- If a version is not listed, confirm that its GitHub Release exists and
  contains a wheel or source archive.
- If the release workflow fails, inspect its job logs on the Actions page
  before retrying.
- Do not move or overwrite an existing version tag to publish a correction.
  Increment the project version and publish a new release.
