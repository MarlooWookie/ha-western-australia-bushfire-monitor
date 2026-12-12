# Local trial and publishing

This update is prepared locally; **the 0.5.1 changes have not been committed, pushed or published by the assistant**. The included workflow runs checks and builds images with `push: false`; it has read-only repository permissions and no registry login.

## Before the first release

1. Review [feed validation and limitations](FEED_VALIDATION.md). Retest the saved-format assumptions when provider templates change. Do not make repeated live requests to run the unit tests.
2. Complete a local HAOS pilot using [the installation guide](../wa_bushfire_monitor/DOCS.md). Confirm both source health and the location-specific readings. The theatre is the initial deployment, not a hardcoded product identity.
3. Verify the actual MQTT integration discovers entities, preserves unavailable states and recovers after Home Assistant and broker restarts. Confirm database persistence across add-on stop/start and upgrade, and restore a test backup.
4. Review the software licence and third-party notices. Keep real snapshots, options, API keys, broker credentials and local paths out of the Git history. Synthetic fixtures are safe to publish under the software licence.
5. Keep the existing repository URL stable: `https://github.com/MarlooWookie/ha-western-australia-bushfire-monitor`. Review repository metadata and maintainer contact before release.
6. Keep `stage: experimental` until the field pilot supports a stronger claim. Preserve the explicit limitations in release notes. Update version consistently in the add-on config, package, Docker default and CI build argument.

## Publish source, only when approved

For the existing repository, open GitHub Desktop, review the changed files, enter the supplied summary and description, choose **Commit to main**, then **Push origin**. If uploading through GitHub’s website, upload the extracted repository contents at the existing repository root, including the hidden `.github` folder; do not upload the ZIP itself or add another enclosing folder. No push or publication is run automatically.

Users can then add the repository URL through **Settings → Add-ons → Add-on Store → Repositories**, or **Settings → Apps → Install app → Repositories** on versions using the newer name. This package builds locally on the user’s host because `config.yaml` has no `image` field. No registry package is needed for the first source release.

The official [repository guide](https://contributors.home-assistant.io/apps/guides/repository/) describes repository discovery and installation. Keep the chosen Git URL stable: a different URL or branch may give Supervisor a different repository identity and therefore a separate data volume.

## Optional prebuilt images

For faster installations, a later approved release can publish a multi-architecture OCI image for `linux/arm64` and `linux/amd64`, using a version tag matching `config.yaml`. Then add the real `image:` URL. Follow the [official image publishing guide](https://contributors.home-assistant.io/apps/guides/publishing/), review registry visibility and authenticate using the release platform’s secret store.

Do not just change CI to `push: true` without selecting and approving the destination. Version-tagged public images should have provenance, an SBOM, and reviewed dependency/base-image updates. The current Dockerfile pins the Python base manifest digest and all runtime Python dependencies. CI action major-version tags should be reviewed/pinned to immutable commits before a hardened release process is enabled.

## Release acceptance

- Clean checkout: unit tests and lint pass; both image builds and smoke checks pass.
- Confirm bundled card registration, card picker, visual editor, unavailable states, mobile layout and light/dark themes in a real Home Assistant frontend.
- Physical HAOS/ARM64 pilot: configuration form, installation, discovery, outages, reboot, persistence and restore verified.
- No unvalidated optional provider claimed as supported.
- No numeric FBI, four-day RSS coverage or authoritative no-ban status promised.
- Public README, version, changelog, licence and contact links reviewed.
- External publication explicitly approved.
