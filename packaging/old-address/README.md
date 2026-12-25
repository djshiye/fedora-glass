# The old address after the rename

GitHub Pages serves a repository's site under its name and does not follow a rename. PCs set up
before the repository was renamed to everglass update from `https://djshiye.github.io/fedora-glass`.
Dino's user site, the repository `djshiye/djshiye.github.io`, serves that path once no repository
called fedora-glass has a site of its own, so a copy of the Everglass site lives there.

Why not a new repository called fedora-glass? It would end GitHub's own redirects from the old
name (release downloads, `git clone`, the API), which older signers, scripts and Elite rely on.

Set up once (the user site repository must be public, with Pages built by GitHub Actions):

- `.github/workflows/old-address.yml`: this folder's `old-address.yml`
- `RPM-GPG-KEY-fedora-glass`: a copy of `packaging/RPM-GPG-KEY-fedora-glass`

The workflow copies the site every 6 hours (and when started by hand), checks each file against
the site's `files.txt` (written by dnf-repo.yml) and every signed index against Dino's key, and
never goes back to an older version. Run it once before the rename: the copy then waits unseen
behind the fedora-glass site and takes over the moment the rename happens.

GitHub turns off scheduled workflows in a public repository after 60 days without a commit. The
packages since the rename point PCs at the new address, so a PC needs the copy only until its
first update after the rename. When the schedule is turned off, start the workflow by hand (or
push any commit) to turn it back on.
