"""End-to-end test harness for the jinja2config compile pipeline.

These tests exercise the *real* code paths inside a container that mirrors the
add-on runtime (jinjanator, prettier, gettext): they source the actual shell
functions from ``jinja2config.sh`` and feed them synthetic inotify events, then
compare the compiled YAML against golden files under ``tests/expected``.

The example config lives at ``/config`` (as it does in a real Home Assistant
install) so the documented absolute ``/config/...`` imports resolve exactly as
they do in production.

Regenerate the golden files after an intentional output change with:

    REGEN_EXPECTED=1 pytest tests
"""
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

import pytest

REPO = Path("/app")
SCRIPT = REPO / "rootfs/usr/bin/jinja2config.sh"
FIND_DEPENDENTS = REPO / "rootfs/etc/jinja2config/find_dependents.py"
CUSTOMIZE_TEMPLATE = REPO / "rootfs/etc/jinja2config/j2_customizations.py.template"
EXPECTED = REPO / "tests/expected"
CONFIG_DIR = Path("/config")

EXAMPLES = {
    "default": REPO / "tests/example_config",
    "custom": REPO / "tests/example_config_custom",
}

# Custom delimiters matching tests/example_config_custom and the PR's live test.
CUSTOM_DELIMS = {
    "J2_VAR_START": "(((", "J2_VAR_END": ")))",
    "J2_BLOCK_START": "((*", "J2_BLOCK_END": "*))",
    "J2_COMMENT_START": "((#", "J2_COMMENT_END": "#))",
}
_DELIM_KEYS = (
    "J2_VAR_START", "J2_VAR_END", "J2_BLOCK_START",
    "J2_BLOCK_END", "J2_COMMENT_START", "J2_COMMENT_END",
)


def _render_customizations(dest_dir, delims):
    """Render j2_customizations.py from the template exactly as run.sh does."""
    env = dict(os.environ)
    for key in _DELIM_KEYS:
        env[key] = (delims or {}).get(key, "")
    template = CUSTOMIZE_TEMPLATE.read_text()
    rendered = subprocess.run(
        ["envsubst"], input=template, env=env,
        text=True, capture_output=True, check=True,
    ).stdout
    (dest_dir / "j2_customizations.py").write_text(rendered)


class Harness:
    def __init__(self, profile):
        self.profile = profile
        delims = CUSTOM_DELIMS if profile == "custom" else None

        # Fresh /config from the pristine example so tests don't leak into each other.
        if CONFIG_DIR.exists():
            shutil.rmtree(CONFIG_DIR)
        shutil.copytree(EXAMPLES[profile], CONFIG_DIR)

        # JINJA2CONFIG_DIR must hold find_dependents.py plus a matching
        # j2_customizations.py; keep it isolated in a temp dir.
        self.helper_dir = Path(tempfile.mkdtemp(prefix="j2helper-"))
        shutil.copy(FIND_DEPENDENTS, self.helper_dir / "find_dependents.py")
        _render_customizations(self.helper_dir, delims)

    def _env(self):
        env = dict(os.environ)
        env["HASS_CONFIG_DIR"] = str(CONFIG_DIR)
        env["JINJA2CONFIG_DIR"] = str(self.helper_dir)
        return env

    def abs(self, rel):
        return str(CONFIG_DIR / rel)

    def fire(self, event, rel):
        """Dispatch a synthetic inotify event through the real handle_event()."""
        path = CONFIG_DIR / rel
        directory = str(path.parent) + "/"
        subprocess.run(
            ["bash", "-c", f'source "{SCRIPT}"; handle_event "$1" "$2" "$3"',
             "_", directory, event, path.name],
            env=self._env(), check=True, capture_output=True, text=True,
        )

    def find_dependents(self, rel):
        result = subprocess.run(
            ["python3", str(self.helper_dir / "find_dependents.py"),
             self.abs(rel), str(CONFIG_DIR)],
            env=self._env(), check=True, capture_output=True, text=True,
        )
        return sorted(line for line in result.stdout.splitlines() if line.strip())

    def exists(self, rel):
        return (CONFIG_DIR / rel).exists()

    def write(self, rel, text):
        (CONFIG_DIR / rel).write_text(text)

    def remove(self, rel):
        (CONFIG_DIR / rel).unlink()

    def check(self, rel, expected_name=None):
        """Assert a compiled output matches its golden file (REGEN_EXPECTED writes it)."""
        produced = (CONFIG_DIR / rel).read_text()
        dest = EXPECTED / self.profile / (expected_name or rel)
        if os.environ.get("REGEN_EXPECTED"):
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(produced)
        assert produced == dest.read_text(), f"{rel} does not match golden {dest}"

    def cleanup(self):
        shutil.rmtree(self.helper_dir, ignore_errors=True)


@pytest.fixture
def harness():
    created = []

    def _make(profile="default"):
        h = Harness(profile)
        created.append(h)
        return h

    yield _make
    for h in created:
        h.cleanup()
