# End-to-end tests

These tests compile the example configs through the **real** add-on pipeline and
diff the result against golden YAML files. They run inside a container that
mirrors the add-on runtime (Alpine + jinjanator + prettier + gettext + inotify
tools), so the only thing your machine needs is Docker.

## Running

```sh
tests/run.sh                 # build the image and run the suite
tests/run.sh -k custom -v    # extra args are passed through to pytest
```

CI runs the same image via [.github/workflows/tests.yml](../.github/workflows/tests.yml).

## How it works

- The example configs are copied to `/config` inside the container, matching a
  real Home Assistant install, so the documented absolute `/config/...` imports
  resolve exactly as they do in production.
- `conftest.py` sources the actual functions from `rootfs/usr/bin/jinja2config.sh`
  and feeds them synthetic inotify events (`handle_event`), exercising the real
  `compile` / `remove` / `recompile_dependents` code and the real
  `find_dependents.py`.
- Compiled output is compared against golden files under `tests/expected/`.

## Layout

| Path | Purpose |
| --- | --- |
| `example_config/` | Config tree using the default delimiters |
| `example_config_custom/` | Config tree using custom `(((...)))` / `((* *))` delimiters |
| `expected/` | Golden compiled `.yaml` output (`default/` and `custom/`) |

## Regenerating golden files

After an intentional change to the output, regenerate the goldens and review the
diff before committing:

```sh
REGEN_EXPECTED=1 tests/run.sh
git diff tests/expected
```
