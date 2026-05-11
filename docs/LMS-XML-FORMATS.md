# LMS Plugin XML Format Reference

This document is my notes around the two main XML formats used in the Lyrion Music Server (LMS)
plugin ecosystem. Well rather, it describes what I found in the LMS source (with a 
bit of searching and LLMs help to review the code).

The per-plugin `install.xml` manifest and the repository-level
`extensions.xml` (repo XML) file. Both are parsed by code in
`Slim/Utils/PluginManager.pm` and `Slim/Utils/ExtensionsManager.pm` respectively.

There is no DTD or XSD schema for either format - validation is entirely in-code.

---

## 1. Per-Plugin `install.xml`

**Parsed by**: `Slim::Utils::PluginManager::_parseInstallManifest`
(PluginManager.pm line 675)

**Parser**: `XML::Simple::XMLin($file, SuppressEmpty => undef)` - no schema
validation beyond what the code enforces.

**Root element**: `<extension>` (singular)

### 1.1 Mandatory Fields

These must be present or the plugin will not load.

| Element | Location | Description |
|---|---|---|
| `<module>` | Child of `<extension>` | Fully qualified Perl package name, e.g. `Plugins::SlimPing::Plugin` or `Slim::Plugin::InfoBrowser::Plugin`. If absent → `INSTALLERROR_NO_MODULE`. If present but fails to `require` at load time → `INSTALLERROR_FAILED_TO_LOAD`. |
| `<targetApplication>` | Child of `<extension>` | Must be a **hashref** (XML element with children), not a plain string. Must contain `<minVersion>` and `<maxVersion>` children. If absent or not a hashref → `INSTALLERROR_INVALID_VERSION`. |

#### `<targetApplication>` children

| Child | Required? | Description |
|---|---|---|
| `<minVersion>` | **Yes** | Minimum LMS server version, e.g. `8.5`. Compared against `$::VERSION` via `Slim::Utils::Versions::checkVersion()`. |
| `<maxVersion>` | **Yes** | Maximum LMS server version. Use `*` for unbounded. Compared via the same version checker. |
| `<id>` | No | Application name, e.g. `SlimServer` or `Lyrion Music Server`. **Not validated** — purely informational. |

The version check logic (`_checkPluginVersion`, line 798):

```perl
if (!Slim::Utils::Versions->checkVersion($::VERSION, $min, $max)) {
    return 0;  # → INSTALLERROR_INVALID_VERSION
}
```

A user can override the maxVersion cap by enabling "use unsupported extensions"
in LMS settings, which forces `maxVersion` to `*`.

### 1.2 Optional but Validated Fields

| Element | Description |
|---|---|
| `<defaultState>` | `enabled` or `disabled`. Can also be an OS-keyed hashref for per-platform defaults, e.g.: `<defaultState><Windows>disabled</Windows><other>enabled</other></defaultState>`. If absent, defaults to `enabled`. Only used on first-ever install (when no preference has been persisted in `plugin.state`). |
| `<targetPlatform>` | Can appear multiple times. Format: `OS` or `OS-Arch`, e.g. `Unix`, `Linux`, `arm-linux`, `Windows`, `Darwin`. OS name is matched case-insensitively against `Slim::Utils::OSDetect::details()->{'os'}`; arch against `->{'osArch'}`. If **any** platforms are listed and none match, the plugin gets `INSTALLERROR_INCOMPATIBLE_PLATFORM` and is force-disabled. If no `<targetPlatform>` elements exist, platform checking is **skipped** (the plugin runs everywhere). |
| `<enforce>` | Set to `1` to make the plugin un-disableable from the UI. Enforced plugins are hidden from the plugin manager and loaded even in failsafe mode. Used by core infrastructure plugins only. |
| `<needsMySB>` | **Deprecated**. If present and truthy (not matching `/false\|no/i`), the plugin is skipped with a "mysqueezebox.com is no longer available" error. Do not include in new plugins. |

### 1.3 Informational / UI Fields

These are read by `XMLin()`, stored in the manifest hash, and used by various
LMS subsystems. None are validated — all are optional.

| Element | Used by | Description |
|---|---|---|
| `<name>` | PluginManager, Base, ExtensionsManager | A **localisation token** (not a human-readable string), e.g. `PLUGIN_BOOKISHG`. Maps to a translated string via `strings.txt`. |
| `<description>` | ExtensionsManager | Localisation token for the description, e.g. `PLUGIN_BOOKISH_DESC`. |
| `<version>` | PluginDownloader, ExtensionsManager | Version string for update checking, e.g. `0.3.0001-dev`. |
| `<creator>` | ExtensionsManager | Author name(s), e.g. `DJWillis`. |
| `<email>` | ExtensionsManager | Contact email address. |
| `<homepageURL>` | ExtensionsManager | URL for more information about the plugin. |
| `<id>` | OPMLBased | A UUID/GUID for the plugin, e.g. `eb674be0-4f08-44f0-8fbd-89911950145e`. Optional but widely used by convention and just a good shout. |
| `<icon>` | Base, OPMLBased | Relative path to the plugin icon file, e.g. `plugins/SlimPing/html/images/icon_svg.png`. |
| `<optionsURL>` | ExtensionsManager | Relative path to the settings page, e.g. `plugins/SlimPing/settings/slimping_settings.html`. |
| `<category>` | ExtensionsManager | One of: `musicservices`, `radio`, `hardware`, `skin`, `information`, `playlists`, `scanning`, `tools`, `misc`. Used for grouping in the plugin manager UI. |
| `<playerMenu>` | Base | Which player menu the plugin appears under. Values: `HOME`, `SETTINGS`, `PLUGINS` (default if absent), `BROWSE_MUSIC`, `GAMES`, `RADIO`. (Not really sure this works) |
| `<type>` | None | Legacy field. Appears in many files as `2` with comment `<!-- type=extension -->` but is **never read** by any LMS code. |

### 1.4 Fields Injected at Parse Time (Not in XML)

PluginManager adds these to the manifest hash after parsing:

| Field | Source |
|---|---|
| `basedir` | Set to `dirname($file)` — the directory containing `install.xml`. |
| `error` | Set to one of `INSTALLERROR_SUCCESS`, `INSTALLERROR_NO_MODULE`, `INSTALLERROR_INVALID_VERSION`, `INSTALLERROR_INCOMPATIBLE_PLATFORM`, `INSTALLERROR_FAILED_TO_LOAD`. |
| `defaultState` | Read from XML, then **removed** from the manifest and stored in `plugin.state` prefs. |

### 1.5 Plugin Name Extraction

The plugin name is derived from `<module>` content, in order of precedence:

1. If module matches `^Plugins::(.*)::` → the captured group is the plugin name.
2. If module matches `^Slim::Plugin::(.*)::` → the captured group is the plugin name.
3. Otherwise → the parent directory name containing `install.xml` is used.

This name is used as the key in `plugin.state` preferences, for logging, and
for UI display (via localisation lookup of the `<name>` token).

### 1.6 Minimal Valid Example

```xml
<?xml version="1.0"?>
<extension>
    <name>PLUGIN_MYPLUGIN</name>
    <module>Plugins::MyPlugin::Plugin</module>
    <version>1.0</version>
    <description>PLUGIN_MYPLUGIN_DESC</description>
    <creator>Author Name</creator>
    <defaultState>enabled</defaultState>
    <targetApplication>
        <id>Lyrion Music Server</id>
        <minVersion>9.0</minVersion>
        <maxVersion>*</maxVersion>
    </targetApplication>
</extension>
```

---

## 2. Repository XML (`extensions.xml`)

**Parsed by**: `Slim::Utils::ExtensionsManager::_parseResponse` +
`_parseXML` (ExtensionsManager.pm lines 494 and 548)

**Parser**: `XML::Simple::XMLin()` with explicit options for key attributes,
content keys, group tags, and forced arrays. This is more structured than the
`install.xml` parsing.

**Root element**: `<extensions>` (plural)

### 2.1 Repository-Level Structure

```xml
<?xml version="1.0"?>
<extensions>
    <details>
        <title lang="EN">Repository Display Name</title>
    </details>
    <plugins>
        <plugin name="..." version="..." minTarget="..." maxTarget="...">
            ...
        </plugin>
        <!-- more <plugin> entries -->
    </plugins>
    <applets>
        <applet name="..." version="..." target="jive" minTarget="..." maxTarget="...">
            ...
        </applet>
    </applets>
    <wallpapers>
        <wallpaper name="..." url="..." />
    </wallpapers>
    <sounds>
        <sound name="..." url="..." />
    </sounds>
</extensions>
```

All four container elements (`<plugins>`, `<applets>`, `<wallpapers>`, `<sounds>`)
are optional — a repo can include any subset.

The `<details>` section is optional. If present, `<title lang="EN">` provides
the repository's display name in the plugin manager. If absent, the repo URL
is used as the title.

### 2.2 `<plugin>` and `<applet>` Entry Format

Each entry is a child of `<plugins>` or `<applets>` respectively.

#### Attributes (on the `<plugin>` / `<applet>` element itself)

| Attribute | Required? | Description |
|---|---|---|
| `name` | **Yes** | The plugin/applet name. Must match the file naming of the Lua/Perl packages. Used as the unique key for deduplication and update matching. |
| `version` | **Yes** | Version string. Used to decide if a newer version should be installed (compared via `Slim::Utils::Versions::compareVersions`). |
| `minTarget` | **Yes** | Minimum target software version. Compared against the server version. Entries not matching are filtered out. |
| `maxTarget` | **Yes** | Maximum target software version. Use `*` for unbounded. |
| `target` | No (plugin) / Yes (applet) | For **applets**: typically `jive` (SqueezePlay target). For **plugins**: if set, specifies the target platform architecture. Multiple values separated by `|`, from `windows`, `mac`, `unix`. If absent on a plugin entry, the entry matches all platforms. The comparison is a regex match against the client's reported OS (`$target =~ qr/$targetRE/`). |

#### Child elements (all optional)

| Element | Description |
|---|---|
| `<title lang="EN">` | Localised title. `lang` attribute is the key — ExtensionsManager looks up the client's language, falling back to `EN`. If absent, the `name` attribute is used as the title. |
| `<desc lang="EN">` | Localised description. Same language resolution as `<title>`. |
| `<changes lang="EN">` | Localised changelog. Can also be a plain string (non-localised). |
| `<creator>` | Author name(s). |
| `<category>` | One of: `musicservices`, `radio`, `hardware`, `skin`, `information`, `playlists`, `scanning`, `tools`, `misc`. |
| `<email>` | Contact email. |
| `<url>` | **Critical**. URL to the zip file containing the plugin. This is what LMS downloads and extracts. |
| `<sha>` | SHA1 digest of the zip file (lowercase hex). Verified after download before extraction. Plugin only — not used for applets. |
| `<link>` | URL for a web page describing the plugin in more detail. Plugin only. |
| `<icon>` | Public URL to a plugin icon image, shown in the plugin manager. |
| `<installations>` | A count string (display-only). |
| `<path>` | An optional install path hint. |

### 2.3 Matching / Filtering Logic

When LMS queries a repository, it passes its OS target, server version, and
language. `_parseXML` (line 548) filters entries:

1. **Target platform match**: If the client provides a `target` and the entry
   has a `target` attribute, the entry is skipped unless `$clientTarget =~ qr/$entryTarget/`.
   If the entry has no `target`, it matches all platforms.

2. **Version range match**: If the entry has both `minTarget` and `maxTarget`,
   the client version must fall within `[minTarget, maxTarget]` per
   `Slim::Utils::Versions::checkVersion`. If the entry omits these, version
   filtering is skipped for that entry.

3. **Deduplication**: Across all repos, entries with the same `name` are
   deduplicated, keeping only the highest `version`. Multiple entries for the
   same plugin at the same version are collapsed.

4. **Language resolution**: For `<title>`, `<desc>`, and `<changes>`, the
   client's language is looked up first; falls back to `EN`.

### 2.4 Minimal Valid Plugin Entry

```xml
<plugin name="MyPlugin" version="1.0" minTarget="8.5" maxTarget="*">
    <title lang="EN">My Plugin</title>
    <creator>Author</creator>
    <url>https://example.com/MyPlugin-1.0.zip</url>
    <sha>abc123def456...</sha>
</plugin>
```

The bare minimum that will parse and match:
- `name` attribute
- `version` attribute
- `minTarget` and `maxTarget` attributes (to pass version filtering)
- `<url>` child element (to actually install)

### 2.5 Wallpaper and Sound Entries

Minimal format — only `name` and `url` are required:

```xml
<wallpaper name="WallpaperName" url="https://example.com/wallpaper.jpg" />
<sound     name="SoundName"     url="https://example.com/sound.mp3"     />
```

These can also include the same optional children as plugin entries (`<title>`,
`<creator>`, etc.).

### 2.6 Caching

Repository XML is cached via `Slim::Utils::Cache` with a 5-minute TTL
(cache key: `{$repoUrl}_XML`). The cache is per-repo-URL.

---
