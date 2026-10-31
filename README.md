# lrm — LMS Repo Manager

Python CLI tool for building, managing, and deploying Lyrion Music Server plugin repositories.

Build once, promote the exact same artifact to any profile. Supports multi-plugin
workspaces, per-plugin repo metadata, auto-versioning, and local serving for LMS
testing.

Built for my own workflow developing Bookish and SlimPing and other plugings, hosting my own small
local and dev repos and giving me something ready to copy to a web server for testers to add to LMS.

## Install

Requires Python 3.11+.

Modern Python distributions enforce PEP 668. System-wide `pip install` is blocked
by default - use a virtual environment:

```bash
python3 -m venv .venv
source .venv/bin/activate     # Linux/macOS
# .venv\Scripts\activate      # Windows

pip install -e .              # editable install (recommended for development)
```

Or install with `pipx` for automatic isolation:

```bash
pipx install .
```

For Netlify deploy support:

```bash
pip install -e '.[netlify]'
```

## Quick Start

```bash
# Create a workspace
lrm init

# Edit workspace.toml — set plugin paths, profile URLs, and optional metadata
# workspace-sample.toml is similar to what I use myself

# Build all plugins with auto-version-bump from last version, promote, and serve
lrm build --all --serve

# Promote the latest pool builds to production (both channels at once)
lrm promote --all --to prod --channel stable dev

# Deploy (prints rsync command, or --netlify for API push)
lrm deploy --profile prod
```

## Configuration

`workspace.toml` example:

```toml
[repo]
title = "My LMS Plugins"

# Simple form — path only, title/desc derived from filename in repo XML
[plugins]
SlimPing = "../lms-opensubsonic/SlimPing"

# Extended form — set the title and description shown in the LMS plugin manager
[plugins.Bookish]
path = "../lms-abs-bookish/Audiobookshelf"
title = "Bookish - Use Audiobookshelf in LMS"
desc = "Browse and listen to your Audiobookshelf library through Lyrion Music Server."
homepage = "https://example.com/bookish/"        # used in the release README
repo = "https://github.com/you/bookish"          # used in the release README
license = "GPL-3.0-or-later"                     # optional licence label

[channels.stable]
file = "lms-repo.xml"
title = "Stable Releases"

[channels.dev]
file = "dev.xml"
title = "Development Builds"

[profiles.local]
url = "http://localhost:7890"
output = "output/local"

[profiles.prod]
url = "https://example.com"
output = "output/prod"

[pool]
keep = 10   # versions per plugin to keep in the build pool

[defaults]
profile = "local"
channel = "dev"
keep = 2    # versions per plugin to keep in profile output
```

### Optional: `inc_repo/` directory

Place a directory called `inc_repo/` next to `workspace.toml` with static files
(`robots.txt`, `favicon.ico`, etc.). Its contents are copied into every profile
output on promotion alongside the plugin zips.

### Plugin icons

If the plugin's `install.xml` contains an `<icon>` tag, the icon is copied from
the source tree into the profile output as `<pluginname>.png` and included in the
generated repo XML as an `<icon>` url element.

### Release contents

Each plugin zip contains the plugin directory, its `install.xml`, a `LICENSE`
copied from the plugin's repository, and a generated `README.md` that states the
plugin name, version, build date, licence, project site and source repository.
That makes a downloaded zip self-describing rather than just a directory of Perl
modules.

Optional plugin keys control the generated README:

| Key | Meaning |
|---|---|
| `homepage` | end-user project site URL |
| `repo` | source repository and issue tracker URL |
| `license` | short licence label, e.g. `GPL-3.0-or-later` |
| `license_file` | explicit licence file, relative to the plugin source |

The licence file is discovered automatically in the plugin directory or its two
parent directories (`LICENSE`, `LICENSE.md`, `LICENSE.txt`, `COPYING`,
`COPYING.md`) when `license_file` is not set.

## Commands

| Command | Description |
|---|---|
| `lrm build [PLUGIN] [VERSION]` | Build zip in pool. Omitting version auto-bumps from install.xml. |
| `lrm build --all [--serve]` | Build all configured plugins, optionally serve afterwards. |
| `lrm promote PLUGIN VERSION --to PROFILE` | Copy from pool to profile, regenerate XML. |
| `lrm promote --all --to PROFILE [--channel CH ...]` | Promote latest of every plugin, optionally to multiple channels. |
| `lrm remove PLUGIN --from PROFILE [--channel CH]` | Remove from profile (scoped to channel, or all channels). |
| `lrm list [--profile PROFILE] [--pool]` | List promoted plugins or pool contents. |
| `lrm serve [--profile PROFILE] [--port PORT]` | Start HTTP server. Port and hostname default from the profile URL. |
| `lrm clean --pool [--keep N]` | Remove old pool builds, keeping last N per plugin. |
| `lrm clean --profile PROFILE [--keep N]` | Remove old profile builds and regenerate XML. |
| `lrm deploy --profile PROFILE [--netlify]` | Print rsync command or push to Netlify. |
| `lrm init [PATH]` | Create a starter workspace.toml. |

### Build and auto-versioning

When `VERSION` is omitted, `lrm build` reads the current version from the
plugin's `install.xml`, increments the last numeric segment (preserving
zero-padding and any suffix), and writes the new version back to the source file.
Examples: `0.3.0017-dev` → `0.3.0018-dev`, `1.0.0` → `1.0.1`.

### Pool and profile cleaning

- **Pool** (`lrm clean --pool` or auto-cleaned after each build): keeps
  `pool.keep` versions per plugin (falls back to `defaults.keep`, then 10).
- **Profile output** (auto-cleaned after each promotion): keeps `defaults.keep`
  versions per plugin (falls back to 2).

## Development

```bash
# Run tests
python3 -m pytest tests/ -v
```

## More info on the LMS XML files for Plugins and Extentions (Repos)

Just some notes (that may not be 100% correct) I put togehter on the formats and fields used.

[docs/LMS-XML-FORMATS.md](docs/LMS-XML-FORMATS.md)

## Licence

GPL3

## Note

LLM assisted as honestly, I am lazy and it helped me quickly turn my existing scrappy scripts into something presentable and potentially more generalised.