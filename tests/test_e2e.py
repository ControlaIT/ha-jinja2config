"""End-to-end tests for the Jinja2 -> YAML compile & dependency-watch pipeline.

See conftest.py for how the harness drives the real jinja2config.sh functions.
"""


def _compile(h, *rels):
    for rel in rels:
        h.fire("MODIFY", rel)


def test_standalone_yaml_jinja_compiles(harness):
    """A *.yaml.jinja with no imports compiles to its own .yaml."""
    h = harness()
    h.fire("MODIFY", "climate.yaml.jinja")
    h.check("climate.yaml")


def test_yaml_jinja_with_shared_partial_compiles(harness):
    """Importing a shared partial (transitively) renders correctly."""
    h = harness()
    h.fire("MODIFY", "sensors.yaml.jinja")
    h.check("sensors.yaml")


def test_editing_partial_recompiles_all_direct_dependents(harness):
    """Editing a shared partial recompiles every *.yaml.jinja that imports it."""
    h = harness()
    _compile(h, "sensors.yaml.jinja", "binary_sensors.yaml.jinja")
    # Wipe outputs so their reappearance proves a recompile was triggered.
    h.remove("sensors.yaml")
    h.remove("binary_sensors.yaml")

    h.fire("MODIFY", "partials/vars.jinja")

    assert h.exists("sensors.yaml"), "direct dependent was not recompiled"
    assert h.exists("binary_sensors.yaml"), "second dependent was not recompiled"
    h.check("sensors.yaml")
    h.check("binary_sensors.yaml")


def test_editing_transitive_partial_recompiles_dependents(harness):
    """Editing a leaf partial recompiles files that import it only indirectly."""
    h = harness()
    _compile(h, "sensors.yaml.jinja", "binary_sensors.yaml.jinja")
    h.remove("sensors.yaml")
    h.remove("binary_sensors.yaml")

    # base.jinja is imported by vars.jinja, which the sensors import.
    h.fire("MODIFY", "partials/base.jinja")

    assert h.exists("sensors.yaml"), "transitive dependent was not recompiled"
    assert h.exists("binary_sensors.yaml"), "transitive dependent was not recompiled"


def test_partial_does_not_compile_to_its_own_yaml(harness):
    """Plain partials have no .yaml output of their own."""
    h = harness()
    h.fire("MODIFY", "partials/vars.jinja")
    assert not h.exists("partials/vars.yaml")


def test_deleted_partial_still_resolves_dependents(harness):
    """Regression: a deleted partial (gone from disk) must still list dependents.

    Before the fix, find_dependents built its file set from an os.walk that no
    longer saw the deleted file, so importers could never resolve back to it and
    dependents were silently left stale.
    """
    h = harness()
    h.remove("partials/base.jinja")

    deps = h.find_dependents("partials/base.jinja")

    assert deps == sorted([
        h.abs("binary_sensors.yaml.jinja"),
        h.abs("sensors.yaml.jinja"),
    ])


def test_deleting_yaml_jinja_removes_its_output(harness):
    """Deleting a *.yaml.jinja removes the generated .yaml."""
    h = harness()
    h.fire("MODIFY", "sensors.yaml.jinja")
    assert h.exists("sensors.yaml")

    h.fire("DELETE", "sensors.yaml.jinja")
    assert not h.exists("sensors.yaml")


def test_non_jinja_file_is_ignored(harness):
    """Events for non-.jinja files are skipped entirely."""
    h = harness()
    h.write("notes.txt", "not a template\n")
    h.fire("MODIFY", "notes.txt")
    assert not h.exists("notes.yaml")
    assert not h.exists("notes")


def test_custom_delimiters_compile(harness):
    """Custom delimiters (((...))) / ((* *)) compile correctly."""
    h = harness("custom")
    h.fire("MODIFY", "greeting.yaml.jinja")
    h.check("greeting.yaml")


def test_custom_delimiters_partial_recompiles_dependents(harness):
    """Dependency detection honors custom delimiters end to end."""
    h = harness("custom")
    h.fire("MODIFY", "greeting.yaml.jinja")
    h.remove("greeting.yaml")

    h.fire("MODIFY", "vars.jinja")

    assert h.exists("greeting.yaml"), "custom-delimiter dependent was not recompiled"
    h.check("greeting.yaml")


def test_recompile_dependents_clears_marker_and_error_log_on_success(harness):
    """A clean recompile leaves no marker or error log behind."""
    h = harness()
    _compile(h, "sensors.yaml.jinja", "binary_sensors.yaml.jinja")

    h.fire("MODIFY", "partials/vars.jinja")

    assert not h.exists("partials/vars.jinja.recompiling"), \
        "marker should be removed once recompiling finishes"
    assert not h.exists("partials/vars.jinja.recompile-errors.log"), \
        "no error log expected when all dependents compile cleanly"


def test_recompile_dependents_leaves_error_log_when_a_dependent_fails(harness):
    """If any dependent fails to recompile, an error log is left for the changed partial."""
    h = harness()
    _compile(h, "sensors.yaml.jinja", "binary_sensors.yaml.jinja")

    # Break one dependent so it fails to recompile when the shared partial changes.
    h.write(
        "sensors.yaml.jinja",
        "{%- from '/config/partials/vars.jinja' import device_name -%}\n"
        "{{ device_name | no_such_filter }}\n",
    )

    h.fire("MODIFY", "partials/vars.jinja")

    assert not h.exists("partials/vars.jinja.recompiling"), \
        "marker should always be removed once recompiling finishes"
    assert h.exists("partials/vars.jinja.recompile-errors.log"), \
        "an error log should be left when a dependent fails"
    # The still-valid dependent should have compiled fine despite the other's failure.
    h.check("binary_sensors.yaml")
