.. _configuration:

Configuration
=============

This module provides unified configuration management for BUVIS tools with
automatic precedence handling across multiple sources.

.. contents:: Table of Contents
   :local:
   :depth: 2

Overview
--------

The configuration system loads settings from multiple sources with clear
precedence rules:

1. **CLI arguments** (highest priority)
2. **Environment variables** (``BUVIS_*`` prefix)
3. **YAML config files** (auto-discovered)
4. **Model defaults** (lowest priority)

This means a ``--debug`` flag always wins over ``BUVIS_DEBUG=false`` in the
environment, which wins over ``debug: false`` in a YAML file.

Source Mapping
~~~~~~~~~~~~~~

Each Python field maps to CLI, ENV, and YAML sources with consistent naming:

.. list-table:: Mapping Example for ``PhotoSettings``
   :header-rows: 1
   :widths: 25 25 25 25

   * - Python Field
     - CLI Argument
     - Environment Variable
     - YAML Path (in ``buvis-photo.yaml``)
   * - ``debug``
     - ``--debug``
     - ``BUVIS_PHOTO_DEBUG``
     - ``debug``
   * - ``log_level``
     - ``--log-level``
     - ``BUVIS_PHOTO_LOG_LEVEL``
     - ``log_level``
   * - ``library_path``
     - (custom option)
     - ``BUVIS_PHOTO_LIBRARY_PATH``
     - ``library_path``
   * - ``db.host`` (nested)
     - (custom option)
     - ``BUVIS_PHOTO_DB__HOST``
     - ``db.host``

**Naming rules:**

- **CLI**: Built-in options (``--debug``, ``--log-level``) are added automatically. Custom fields require explicit Click options - see `Adding Custom CLI Options`_ below.
- **ENV**: Prefix from ``env_prefix`` + field name in SCREAMING_SNAKE_CASE. Nested fields use ``__`` delimiter.
- **YAML**: Field names as top-level keys of the tool's own ``buvis-<tool>.yaml`` (tool name derived from the prefix), with ``.`` for nesting. A ``<tool>:`` root key is not read.

Adding Custom CLI Options
~~~~~~~~~~~~~~~~~~~~~~~~~

The ``@buvis_options`` decorator only adds ``--debug``, ``--log-level``,
``--config-dir``, and ``--config``. For custom fields, add your own Click
options and pass them to ``cli_overrides``:

.. code-block:: python

    import click
    from buvis.pybase.configuration import ConfigResolver, GlobalSettings
    from pydantic_settings import SettingsConfigDict
    from pathlib import Path

    class PhotoSettings(GlobalSettings):
        model_config = SettingsConfigDict(env_prefix="BUVIS_PHOTO_")
        library_path: Path = Path.home() / "Pictures"
        quality: int = 85

    @click.command()
    @click.option("--library", type=click.Path(exists=True), help="Photo library path")
    @click.option("--quality", type=int, help="JPEG quality (1-100)")
    @click.option("--debug/--no-debug", default=None)
    def main(library: str | None, quality: int | None, debug: bool | None) -> None:
        cli_overrides = {
            k: v for k, v in {
                "library_path": Path(library) if library else None,
                "quality": quality,
                "debug": debug,
            }.items() if v is not None
        }

        resolver = ConfigResolver()
        settings = resolver.resolve(PhotoSettings, cli_overrides=cli_overrides)
        click.echo(f"Library: {settings.library_path}")

For nested fields (e.g., ``db.host``), flatten them in cli_overrides:

.. code-block:: python

    # Nested settings don't have direct CLI support in cli_overrides.
    # Use ENV vars or YAML for nested fields, or restructure as top-level.

Tool-Specific Configuration Files
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Put tool settings in a dedicated file, as top-level keys. The loader reads
``config.yaml``, ``buvis.yaml`` and ``buvis-{tool}.yaml``:

.. code-block:: yaml

    # ~/.config/buvis/buvis-photo.yaml
    library_path: /media/photos
    quality: 90

All files are merged flat, by top-level key. Tool-specific file values override
shared file values for that tool. A ``<tool>:`` section in a shared file is
**not** projected onto that tool: ``photo: {library_path: ...}`` in
``buvis.yaml`` is ignored by the photo tool. Use ``buvis-photo.yaml``, or a
top-level key in a shared file when every tool should see it.

The tool name is derived from ``env_prefix``:

- ``BUVIS_PHOTO_`` → searches for ``buvis-photo.yaml``
- ``BUVIS_`` (default) → only the shared files

A top-level key in ``config.yaml``/``buvis.yaml`` **warns** (never fails) when
the resolving tool does not read it, that is, when it is not one of that tool's
own settings fields or declared deferred keys. Two warnings exist:

- ``'<tool>:' section is ignored`` for a key that is a registered tool's name.
  Move the section's keys to ``buvis-<tool>.yaml``.
- ``unknown configuration key '<key>'`` for anything else. This catches a typo
  (``srouces:`` instead of ``sources:``). It also fires for another tool's key
  written flat in a shared file: the owning tool reads it, every other tool
  warns. Keep a tool's values in its own ``buvis-<tool>.yaml`` and shared
  files for settings every tool reads (``debug``, ``log_level``,
  ``auto_update``, ``adapters``).

The rule goes by file name, so ``--config path/to/config.yaml`` (or
``buvis.yaml``) is warn-only too. Any other explicit or custom-named file
(e.g. ``--config custom.yaml``) still fails hard on an unknown key, unchanged.
A tool's name is known once it is registered under the
``buvis.config_settings`` entry-point group in ``pyproject.toml``.

**Complete example:**

.. code-block:: python

    from buvis.pybase.configuration import GlobalSettings, ToolSettings
    from pydantic_settings import SettingsConfigDict
    from pathlib import Path

    class DatabaseSettings(ToolSettings):
        host: str = "localhost"
        port: int = 5432

    class PhotoSettings(GlobalSettings):
        model_config = SettingsConfigDict(
            env_prefix="BUVIS_PHOTO_",
            env_nested_delimiter="__",
        )
        library_path: Path = Path.home() / "Pictures"
        db: DatabaseSettings = DatabaseSettings()

All equivalent ways to set ``db.host`` to ``"prod.db.local"``:

.. code-block:: bash

    # Environment variable (note double underscore for nesting)
    export BUVIS_PHOTO_DB__HOST=prod.db.local

.. code-block:: yaml

    # YAML (~/.config/buvis/buvis-photo.yaml)
    db:
      host: prod.db.local

.. code-block:: python

    # Python default
    class DatabaseSettings(ToolSettings):
        host: str = "prod.db.local"

Engram
~~~~~~

Engram reads ``~/.config/buvis/buvis-engram.yaml``. Put values for one
machine only in ``~/.local/.config/buvis/buvis-engram.yaml``. Every key is
optional; these are the defaults:

.. code-block:: yaml

    embedding:                       # the shortlist, in order
      - id: Qwen/Qwen3-Embedding-0.6B-GGUF:Q8_0
        endpoint: http://127.0.0.1:8081/v1
      - id: nomic-ai/nomic-embed-text-v1.5-GGUF:Q8_0
        endpoint: http://127.0.0.1:8082/v1
      - id: CompendiumLabs/bge-m3-GGUF:Q8_0
        endpoint: http://127.0.0.1:8083/v1
    pinned_id: null                  # an id from the shortlist
    code:
      exclude_globs: []
    transcripts:
      in_flight_seconds: 600
      error_patterns: null           # or a list of regexes
    pack:
      hard_cap_tokens: 4000
      similar_cap_tokens: 1400
      reuse_cap_tokens: 1000
      findings_cap_tokens: 1000
      prose_cap_tokens: 500
    data_dir: ~/.local/share/engram  # holds engram.db and its .lock and .rebuild-tmp files

Environment variables use the prefix ``BUVIS_ENGRAM_``. One variable replaces
a whole top-level section. A nested integer override such as
``BUVIS_ENGRAM_PACK__HARD_CAP_TOKENS`` does not work. Give the section as JSON
instead:

.. code-block:: bash

    export BUVIS_ENGRAM_PACK='{"hard_cap_tokens": 5000}'
    export BUVIS_ENGRAM_DATA_DIR=/srv/engram

``data_dir`` must be an absolute path (a leading ``~`` is expanded). Engram
validates the settings as a whole: an invalid value in any section stops every
command, also a command that reads only ``code`` and ``transcripts``.

Keep Engram keys in ``buvis-engram.yaml`` only. A key such as ``code`` in the
shared ``config.yaml`` collides with other tools. Engram never writes a
config file, also when no config exists.

**Old config.toml.** Engram used to read ``config.toml`` in its data
directory. When that file is the only Engram config, the operator commands
(``query``, ``index``, ``lookup``, ``status``, ``harvest``, ``pack``,
``memory``) print the equivalent YAML on stdout and exit 1. Save that output
as ``~/.config/buvis/buvis-engram.yaml``. ``nudge`` and ``mcp`` keep their
normal output contracts and print no YAML. When at least one Engram key takes
its value from YAML, the YAML wins and ``config.toml`` is ignored. A key that
an environment variable overrides does not count: if the environment overrides
every Engram key the YAML sets, the preview still appears. Engram never
changes the old file.

Quick Start
-----------

Add configuration to any Click command:

.. code-block:: python

    import click
    from buvis.pybase.configuration import buvis_options, get_settings

    @click.command()
    @buvis_options
    @click.pass_context
    def main(ctx: click.Context) -> None:
        settings = get_settings(ctx)
        if settings.debug:
            click.echo("Debug mode enabled")
        click.echo(f"Log level: {settings.log_level}")

    if __name__ == "__main__":
        main()

This adds ``--debug``, ``--log-level``, ``--config-dir``, and ``--config``
options. Values resolve from CLI > ENV > YAML > defaults.

``--config FILE`` and ``--config-dir DIR`` select both the settings source and,
for tools that load their own YAML plan (e.g. ``backup``, ``sysup``), the tool's
config plan — the wrapper publishes the selection on the Click context and the
tool's ``load_config`` honours it, so the settings and the plan always come from
the same source.

For tool-specific settings, see `Downstream Project Integration`_ or
`Custom Settings Classes`_.

Downstream Project Integration
------------------------------

Step-by-step guide for projects depending on buvis-pybase.

Step 1: Define Settings
~~~~~~~~~~~~~~~~~~~~~~~

.. code-block:: python

    # myproject/settings.py
    from buvis.pybase.configuration import GlobalSettings
    from pydantic_settings import SettingsConfigDict
    from pathlib import Path

    class MyProjectSettings(GlobalSettings):
        model_config = SettingsConfigDict(
            env_prefix="MYPROJECT_",
            env_nested_delimiter="__",
        )
        data_dir: Path = Path.home() / ".myproject"
        verbose: bool = False

Step 2: Wire CLI
~~~~~~~~~~~~~~~~

.. code-block:: python

    # myproject/cli.py
    import click
    from buvis.pybase.configuration import buvis_options, get_settings
    from myproject.settings import MyProjectSettings

    @click.command()
    @buvis_options(settings_class=MyProjectSettings)
    @click.pass_context
    def main(ctx: click.Context) -> None:
        settings = get_settings(ctx, MyProjectSettings)
        if settings.verbose:
            click.echo(f"Data dir: {settings.data_dir}")

Step 3: Configure (any combination)
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

CLI: ``myproject --debug --log-level DEBUG``

Environment:

.. code-block:: bash

    export MYPROJECT_DATA_DIR=/var/data
    export MYPROJECT_VERBOSE=true

YAML (``~/.config/buvis/buvis.yaml``; top-level keys, a ``myproject:`` section
would be ignored):

.. code-block:: yaml

    data_dir: /var/data
    verbose: true

Example: Abbreviations from Config
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Load abbreviation definitions from YAML and pass to ``StringOperator``:

.. code-block:: python

    from buvis.pybase.configuration import GlobalSettings, ToolSettings
    from buvis.pybase.formatting import StringOperator
    from pydantic_settings import SettingsConfigDict

    class FormattingSettings(ToolSettings):
        abbreviations: list[dict] = []

    class DocSettings(GlobalSettings):
        model_config = SettingsConfigDict(env_prefix="DOC_")
        formatting: FormattingSettings = FormattingSettings()

    # In CLI:
    settings = get_settings(ctx, DocSettings)
    expanded = StringOperator.replace_abbreviations(
        text="Use the API",
        abbreviations=settings.formatting.abbreviations,
        level=1,
    )  # -> "Use the Application Programming Interface"

YAML (top-level keys):

.. code-block:: yaml

    formatting:
      abbreviations:
        - API: Application Programming Interface
        - CLI: Command Line Interface

YAML Configuration
------------------

File Locations
~~~~~~~~~~~~~~

Discovered config files are merged in this order, from lowest to highest priority:

1. ``~/.config/buvis/`` (shared config)
2. ``~/.local/.config/buvis/`` (machine-local overrides)
3. ``$BUVIS_CONFIG_DIR/`` (if set; ``--config-dir`` overrides this directory)

The working directory is not searched, so a file in a cloned repository cannot
configure a tool. A settings class opts in with
``config_include_cwd: ClassVar[bool] = True``; no bundled tool does. For a
per-directory file, pass ``--config FILE`` or ``--config-dir DIR``.

Within each directory, files merge in the order ``config.yaml``, ``buvis.yaml``,
then ``buvis-{tool}.yaml``. Later values win per key; nested mappings merge
recursively, and plain list values replace earlier lists. See
:ref:`config-list-merge-directives` to append or remove list entries.
An explicit ``--config FILE`` uses only that file instead of discovered files.

File Format
~~~~~~~~~~~

.. code-block:: yaml

    # ~/.config/buvis/buvis.yaml
    debug: false
    log_level: INFO
    output_format: text
    ollama_model: llama3.2:3b        # optional, enables LLM features
    ollama_url: http://localhost:11434  # default

    # Tool settings go in buvis-<tool>.yaml as top-level keys,
    # not in <tool>: sections here (those are ignored).

Environment Variable Substitution
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

YAML files support environment variable interpolation:

.. code-block:: yaml

    database:
      host: ${DB_HOST}                    # Required - fails if not set
      port: ${DB_PORT:-5432}              # Optional with default
      password: ${DB_PASSWORD}
      connection_string: $${NOT_EXPANDED} # Escaped - becomes literal ${NOT_EXPANDED}

Substitution is applied automatically by ``ConfigResolver`` when it loads YAML:

.. code-block:: python

    from buvis.pybase.configuration import ConfigResolver
    from myapp.settings import PhotoSettings

    resolver = ConfigResolver()
    settings = resolver.resolve(PhotoSettings)

.. _config-list-merge-directives:

List Merge Directives (``key+`` / ``key-``)
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

By default, when config layers merge, a **list value in a higher-priority layer
replaces the lower one wholesale** — a machine-local file that wants to add one
entry to a shared list has to re-list the whole thing. Directive keys let a layer
*add to* or *remove from* a list instead:

- ``key+`` — append the value (a list) to ``key``, order-preserving, skipping
  items already present (dedup). If ``key`` does not exist yet, ``key+`` seeds it.
- ``key-`` — remove each item in the value from ``key``; absent items are a silent
  no-op.
- ``key`` (plain) — replace, exactly as before. A plain ``key`` in a later layer
  **resets** the accumulated list (append/remove history discarded), an explicit
  "start over from here" escape hatch.

.. code-block:: yaml

    # layer 1 — gem/tool default (lowest priority)
    excludes: [node_modules, __pycache__, .venv]

    # layer 2 — user-wide (~/.config/buvis), higher priority: ADD, don't replace
    excludes+: [.terraform, .gradle]

    # layer 3 — machine-local (~/.local/.config/buvis), higher still: ADD one, CANCEL a default
    excludes+: [.cache]
    excludes-: [.venv]

Resolved ``excludes``:
``[node_modules, __pycache__, .terraform, .gradle, .cache]`` — order preserved,
``.venv`` cancelled, duplicates collapsed.

**Rules and constraints:**

- Directives apply to **list-valued keys only**. A ``key+`` / ``key-`` over a
  scalar or dict base raises :class:`~buvis.pybase.configuration.ConfigurationError`
  — never a silent coercion.
- Within one layer, ``+`` applies **before** ``-`` (a layer that both adds and
  removes the same token nets to removed — removal wins, so a machine can
  hard-cancel). This is order-independent of where the keys sit in the file.
- Directives are **stripped** from the merged output: consumers and Pydantic
  models (including strict ``extra="forbid"`` models) see only the plain ``key``.
- Directives accumulate in the loader's low-to-high precedence order, so a
  higher-priority layer's ``+`` / ``-`` sees the lower layers already folded in.

A trailing ``+`` / ``-`` is easy to fat-finger (``exclude+`` vs ``excludes+``),
and a stray directive silently seeds a new key. Pass ``known_keys`` to
``merge_configs`` to warn on a directive that targets an unexpected base key:

.. code-block:: python

    from buvis.pybase.configuration.loader import ConfigurationLoader

    ConfigurationLoader.merge_configs(
        gem_defaults, user_config, machine_config,
        known_keys={"excludes"},  # 'exclude+' would log a warning
    )



The ``GlobalSettings`` base class uses the ``BUVIS_`` prefix in
SCREAMING_SNAKE_CASE. Override ``env_prefix`` on your settings class (as shown
in ``PhotoSettings`` above) to scope variables per tool:

.. code-block:: bash

    export BUVIS_PHOTO_DEBUG=true
    export BUVIS_PHOTO_LOG_LEVEL=DEBUG
    export BUVIS_PHOTO_OUTPUT_FORMAT=json

For nested fields, use double underscores:

.. code-block:: bash

    export BUVIS_PHOTO_MUSIC__NORMALIZE=true
    export BUVIS_PHOTO_MUSIC__BITRATE=256

A nested variable overrides only the key it names. YAML keys beside it are
kept, so ``BUVIS_PHOTO_MUSIC__BITRATE`` leaves a YAML ``music.normalize`` in
place. A variable that names the whole field (``BUVIS_PHOTO_MUSIC`` as JSON)
replaces the whole field.

Ollama Integration
------------------

``GlobalSettings`` includes optional ollama fields available to all tools:

.. list-table::
   :header-rows: 1
   :widths: 25 25 50

   * - Setting
     - Default
     - Description
   * - ``ollama_model``
     - *None* (disabled)
     - Ollama model name (e.g. ``llama3.2:3b``). When set, enables LLM features
       such as tag suggestion during ``bim import``.
   * - ``ollama_url``
     - ``http://localhost:11434``
     - Ollama API base URL.

Configure via environment variables:

.. code-block:: bash

    export BUVIS_OLLAMA_MODEL=llama3.2:3b
    export BUVIS_OLLAMA_URL=http://localhost:11434  # default, usually not needed

Or YAML:

.. code-block:: yaml

    # ~/.config/buvis/buvis.yaml
    ollama_model: llama3.2:3b

If ollama is unreachable when a tool requests it, the call is skipped with a
warning.

Custom Settings Classes
-----------------------

GlobalSettings vs ToolSettings
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Use the right base class:

- **GlobalSettings** (``pydantic_settings.BaseSettings``) - For your root settings class. Loads from environment variables automatically using the ``env_prefix``.
- **ToolSettings** (``pydantic.BaseModel``) - For nested settings within a root class. Does NOT load from env directly; the parent ``GlobalSettings`` handles env resolution for nested fields.

.. code-block:: python

    from buvis.pybase.configuration import GlobalSettings, ToolSettings

    # ToolSettings for nested - no env loading, just structure
    class DatabaseSettings(ToolSettings):
        host: str = "localhost"
        port: int = 5432

    # GlobalSettings for root - loads BUVIS_MYAPP_* from env
    class MyAppSettings(GlobalSettings):
        model_config = SettingsConfigDict(env_prefix="BUVIS_MYAPP_")
        db: DatabaseSettings = DatabaseSettings()  # Nested

    # Environment variable for nested field:
    # BUVIS_MYAPP_DB__HOST=prod.db.local  (double underscore!)

**Why this matters**: If you used ``GlobalSettings`` for nested classes, each would try to load from env independently with potentially conflicting prefixes.

Both classes are **frozen** (immutable) - you cannot modify settings after creation:

.. code-block:: python

    settings = get_settings(ctx, MyAppSettings)
    settings.db.host = "other"  # Raises: ValidationError (frozen)

Composing Settings
~~~~~~~~~~~~~~~~~~

Model tool namespaces with ``ToolSettings`` and compose them into your root
``GlobalSettings`` subclass:

.. code-block:: python

    from typing import Literal
    from buvis.pybase.configuration import GlobalSettings, ToolSettings
    from pydantic_settings import SettingsConfigDict

    class MusicSettings(ToolSettings):
        normalize: bool = True
        bitrate: int = 320

    class PhotoSettings(GlobalSettings):
        model_config = SettingsConfigDict(
            env_prefix="BUVIS_PHOTO_",
            env_nested_delimiter="__",
        )
        resolution: Literal["low", "medium", "high"] = "high"
        watermark: bool = False
        music: MusicSettings = MusicSettings()

Nested environment variables map to these namespaces (for example,
``BUVIS_PHOTO_RESOLUTION=medium`` or ``BUVIS_PHOTO_MUSIC__BITRATE=256``).

Using ConfigResolver Directly
-----------------------------

For non-Click applications or custom resolution:

.. code-block:: python

    from buvis.pybase.configuration import ConfigResolver
    from myapp.settings import PhotoSettings

    resolver = ConfigResolver()
    settings = resolver.resolve(
        PhotoSettings,
        cli_overrides={"debug": True},  # Simulate CLI args
    )

    # Check where each value came from
    print(resolver.sources)  # {"debug": ConfigSource.CLI, "log_level": ConfigSource.DEFAULT}

Security Considerations
-----------------------

Configuration Directory Permissions
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

On POSIX systems, the YAML loader resolves the configuration path one component
at a time and checks, before reading any content, the directory holding the
real file and the directory holding every symlink met on the way, file or
directory link alike. Discovered files, ``--config FILE`` and ``--config-dir``
are all checked through their unresolved paths. A world-writable holding directory is rejected unless it
has the sticky bit and **both** the directory and the entry in it are owned by
root (UID 0) or the process's effective user. The sticky bit alone is
insufficient: another directory owner or entry owner can still replace the
configuration, and anyone can replace a symlink in a world-writable directory.

This is a compatibility change for all discovered layers and explicit
``--config FILE`` selections. Rejection raises ``ConfigurationError``; the CLI
reports the unsafe path and exits without applying the file (braid exits 2).
Remove other-user write permission from the named directory with ``chmod o-w``
or move the configuration into a private directory. The loader never changes
permissions itself.

Ordinary private directories keep their existing behavior. A world-writable
**file** is rejected the same way, even in an accepted directory: any local user
could rewrite it. Fix it with ``chmod o-w <file>``. Non-POSIX platforms,
including Windows, skip these checks because
Unix permission bits and ownership do not describe their access controls.
This check does not assess other ancestors, group permissions, ACLs, or
protect against concurrent filesystem changes between inspection and reading.

A configuration path that exists but cannot be read stops the tool with
``<path>: cannot read config: ...`` instead of being skipped: an unreadable
file, an entry in a directory the user cannot search, a dangling symlink, a
directory in place of a file, or a missing ``--config FILE``.

A discovered config file that is a symlink to a target outside every search
directory is **skipped**, with the warning ``Skipping unsafe config path:
<path>``, and the tool runs without it. This affects per-file links into a
dotfiles repository. Link the whole directory instead
(``~/.config/buvis -> ~/dotfiles/buvis``); that layout loads.

Sensitive Fields
~~~~~~~~~~~~~~~~

Fields matching patterns like ``password``, ``token``, ``api_key``, ``secret``
are automatically:

- Masked in ``__repr__`` output (shows ``***``)
- Logged at INFO level (vs DEBUG for normal fields)
- Hidden in validation error messages

.. code-block:: python

    from buvis.pybase.configuration import SafeLoggingMixin
    from pydantic_settings import BaseSettings

    class SecureSettings(SafeLoggingMixin, BaseSettings):
        api_key: str
        password: str

    s = SecureSettings(api_key="secret123", password="hunter2")
    print(s)  # SecureSettings(api_key='***', password='***')

JSON Size Limits
~~~~~~~~~~~~~~~~

Environment variables containing JSON are limited to 64KB to prevent DoS:

.. code-block:: python

    from buvis.pybase.configuration import SecureSettingsMixin
    from pydantic_settings import BaseSettings

    class MySettings(SecureSettingsMixin, BaseSettings):
        model_config = {"env_prefix": "MYAPP_"}
        complex_config: dict = {}

    # Raises ValueError if MYAPP_COMPLEX_CONFIG exceeds 64KB

Error Handling
--------------

.. code-block:: python

    from buvis.pybase.configuration import (
        ConfigResolver,
        ConfigurationError,
        MissingEnvVarError,
    )
    from myapp.settings import PhotoSettings

    try:
        resolver = ConfigResolver()
        settings = resolver.resolve(PhotoSettings)
    except MissingEnvVarError as e:
        print(f"Missing required env vars: {e.var_names}")
    except ConfigurationError as e:
        print(f"Config error: {e}")

Testing
-------

Testing Code That Uses Settings
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

For unit tests, create settings directly without the resolver:

.. code-block:: python

    import pytest
    from myapp.settings import MyAppSettings

    def test_with_custom_settings():
        # Create settings with test values directly
        settings = MyAppSettings(
            debug=True,
            db={"host": "test-db", "port": 5433},
        )
        assert settings.debug is True
        assert settings.db.host == "test-db"

Mocking get_settings in Click Commands
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Use ``pytest-mock`` to mock ``get_settings`` in CLI tests:

.. code-block:: python

    import pytest
    from click.testing import CliRunner
    from myapp.cli import main
    from myapp.settings import MyAppSettings

    @pytest.fixture
    def mock_settings(mocker):
        settings = MyAppSettings(debug=True)
        mocker.patch("myapp.cli.get_settings", return_value=settings)
        return settings

    def test_cli_with_mocked_settings(mock_settings):
        runner = CliRunner()
        result = runner.invoke(main)
        assert result.exit_code == 0

Testing with Environment Variables
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Use ``monkeypatch`` to set env vars for integration tests:

.. code-block:: python

    def test_settings_from_env(monkeypatch):
        monkeypatch.setenv("BUVIS_MYAPP_DEBUG", "true")
        monkeypatch.setenv("BUVIS_MYAPP_DB__HOST", "env-db")

        from buvis.pybase.configuration import ConfigResolver
        from myapp.settings import MyAppSettings

        resolver = ConfigResolver()
        settings = resolver.resolve(MyAppSettings)

        assert settings.debug is True
        assert settings.db.host == "env-db"

Troubleshooting
---------------

Missing Environment Variables
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

If YAML uses ``${VAR}`` without a default, you'll get ``MissingEnvVarError``:

.. code-block:: yaml

    # buvis.yaml
    database:
      password: ${DB_PASSWORD}  # Fails if not set

    # Fix: provide default
    database:
      password: ${DB_PASSWORD:-}  # Empty string default

YAML Not Loading
~~~~~~~~~~~~~~~~

Check file locations (in order):

1. ``$BUVIS_CONFIG_DIR/buvis.yaml``
2. ``~/.local/.config/buvis/buvis.yaml`` (machine-local overrides)
3. ``~/.config/buvis/buvis.yaml``
4. ``./buvis.yaml``

Debug with:

.. code-block:: python

    from buvis.pybase.configuration import ConfigResolver

    resolver = ConfigResolver()
    settings = resolver.resolve(MySettings)
    print(resolver.sources)  # Shows where each value came from

Precedence Confusion
~~~~~~~~~~~~~~~~~~~~

CLI always wins, then ENV, then YAML, then defaults.

.. code-block:: bash

    # This won't work as expected:
    export BUVIS_DEBUG=true
    myapp --no-debug  # CLI wins -> debug=False

--------------

API Reference
=============

Core Classes
------------

GlobalSettings
~~~~~~~~~~~~~~

.. autoclass:: buvis.pybase.configuration.GlobalSettings
   :members:
   :undoc-members:
   :show-inheritance:

ToolSettings
~~~~~~~~~~~~

.. autoclass:: buvis.pybase.configuration.ToolSettings
   :members:
   :undoc-members:
   :show-inheritance:

ConfigResolver
~~~~~~~~~~~~~~

.. autoclass:: buvis.pybase.configuration.ConfigResolver
   :members:
   :undoc-members:
   :show-inheritance:

ConfigSource
~~~~~~~~~~~~

.. autoclass:: buvis.pybase.configuration.ConfigSource
   :members:
   :undoc-members:
   :show-inheritance:

Mixins
------

SafeLoggingMixin
~~~~~~~~~~~~~~~~

.. autoclass:: buvis.pybase.configuration.SafeLoggingMixin
   :members:
   :undoc-members:
   :show-inheritance:

SecureSettingsMixin
~~~~~~~~~~~~~~~~~~~

.. autoclass:: buvis.pybase.configuration.SecureSettingsMixin
   :members:
   :undoc-members:
   :show-inheritance:

Click Integration
-----------------

.. autofunction:: buvis.pybase.configuration.buvis_options

.. autofunction:: buvis.pybase.configuration.get_settings

The update check honours ``auto_update`` from the configuration file selected by
``--config`` or ``--config-dir``, or found by default discovery. A tool-prefixed
``BUVIS_<TOOL>_AUTO_UPDATE`` overrides it; the global ``BUVIS_AUTO_UPDATE``
applies only when no tool-prefixed variable is set. Command-line overrides are
not applied to this check.

``--debug`` and ``log_level`` (flag, environment or config file, any letter
case) set what the ``logging`` module prints for the command. ``--debug`` shows
everything from ``DEBUG`` up; an explicit ``log_level`` sets that threshold.
Log records print on stderr. With neither set, nothing changes. Records logged
while the configuration itself loads are not shown. The config files that were
read, and the layer of each, are logged once the configuration has loaded.
Tools that run commands through the shell adapter log each command and its
working directory.

Exceptions
----------

.. autoexception:: buvis.pybase.configuration.ConfigurationError
   :members:
   :show-inheritance:

.. autoexception:: buvis.pybase.configuration.ConfigurationKeyNotFoundError
   :members:
   :show-inheritance:

.. autoexception:: buvis.pybase.configuration.MissingEnvVarError
   :members:
   :show-inheritance:

Validators
----------

.. autofunction:: buvis.pybase.configuration.validate_nesting_depth

.. autofunction:: buvis.pybase.configuration.validate_json_env_size

.. autofunction:: buvis.pybase.configuration.get_model_depth

.. autofunction:: buvis.pybase.configuration.is_sensitive_field

Constants
---------

.. autodata:: buvis.pybase.configuration.MAX_NESTING_DEPTH

.. autodata:: buvis.pybase.configuration.MAX_JSON_ENV_SIZE
