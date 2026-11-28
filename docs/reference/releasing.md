# Releasing the firmware

A release is an annotated `v*` tag on `main` and a GitHub release of the same name. The version
reaches the board through the `image_version` substitution in `firmware/yoke.yaml`, which sets
`esphome: project: version`. Home Assistant shows it on the device page, and the `Version` sensor
publishes it, which the board's page shows; the ESPHome version (the "Firmware" sensor) is a
different number.

## Versions

SemVer below 1.0: `v0.MINOR.PATCH`.

- **Minor:** anything you'd notice in Home Assistant or in the readings, a renamed or removed
  entity included. Below 1.0 a minor release may break a dashboard; its notes say how.
- **Patch:** a fix that changes no entity and no reading's meaning.
- **1.0:** when the design settles. Nothing is planned for it yet.

A build between releases carries `git describe --tags --match "v*" --dirty`, such as
`v0.4.0-3-gabc1234`, and a build with no version set says `dev`.

## What serves which version

- **The Install button** on the manual's Pages site serves the generic image built by
  `.github/workflows/firmware-image.yml`, which builds the latest release from its tag, packaged
  by `main`'s `web_image.py`. The same manifest is what each board's `Firmware Update` entity
  reads, so Home Assistant offers boards a release and nothing between
  ([#142](https://github.com/XDGFX/blade-reader/issues/142)). A pull request builds its own head
  instead, to check it, and serves nothing. The manual itself is built from `main`, so the two can
  disagree between releases. A PR that changes the manual for new firmware behaviour is
  therefore followed by a release.
- **Pushing a `v*` tag** runs `.github/workflows/release.yml`, which rebuilds the Pages site on
  `main`. The site deploys from `main` only, by the `github-pages` environment's rule.
- **Boards flashed from `firmware/blade-reader.yaml`** carry whatever the flash command passes;
  see `firmware/README.md`.

## Steps

From the main checkout, on `main`, after the PR has merged and its gates are green:

1. Read `git log --first-parent <last tag>..main -- firmware/` and pick the next version.
2. Tag and push:

   ```sh
   git tag -a v0.5.0 -m "v0.5.0"
   git push origin v0.5.0
   ```

3. Publish the release, with notes that say what changed for someone watching Home Assistant,
   one line per change, each linking its issue, and how to update past anything that breaks:

   ```sh
   gh release create v0.5.0 --title v0.5.0 --notes-file - < notes.md
   ```

4. Flash every board from the tag (the commands are in `firmware/README.md`), and check Home
   Assistant's device page shows the new version.

## Earlier releases

`v0.1.0` to `v0.3.0` were tagged on 28 November 2026 at the commits they name, with the tag
dated to the commit. GitHub dates a release by when it was published, so their notes give the
original date. They carry no binaries: a build of an old commit today wouldn't be the image
that ran then.
