#!/command/with-contenv bashio
# shellcheck shell=bash

# Directory holding the compiler helpers (j2_customizations.py, find_dependents.py).
# Overridable so the functions below can be sourced and exercised by tests.
JINJA2CONFIG_DIR="${JINJA2CONFIG_DIR:-/etc/jinja2config}"

remove() {
  OUTPUT_FILE="$1${2/.jinja}"
  echo "$1$2 deleted, removing: $OUTPUT_FILE"
   rm -f "$OUTPUT_FILE"
}

compile() {
  echo "$1$2 changed, compiling to: $1${2/.jinja}"
  ERROR_LOG_FILE="$1$2.errors.log"
  OUTPUT_FILE="$1${2/.jinja}"
  TEMP_OUTPUT_FILE="${OUTPUT_FILE}.tmp"

  echo "# DO NOT EDIT: Generated from: $2" > "$TEMP_OUTPUT_FILE"
  # Log any errors to an .errors.log file, delete if successful
  # Use j2 with customize file and no data
  if j2 --customize "$JINJA2CONFIG_DIR/j2_customizations.py" "$1$2" >> "$TEMP_OUTPUT_FILE" 2> "$ERROR_LOG_FILE"; then
    mv "$TEMP_OUTPUT_FILE" "$OUTPUT_FILE"
    (rm -f "$ERROR_LOG_FILE" || true)
    echo "Formatting $OUTPUT_FILE with Prettier..."
    prettier --write "$OUTPUT_FILE" --log-level warn || true
    return 0
  else
    (rm -f "$TEMP_OUTPUT_FILE" || true)
    (rm -f "$OUTPUT_FILE" || true)
    echo "Error compiling $1$2!"
    if [ -f "$ERROR_LOG_FILE" ]; then cat "$ERROR_LOG_FILE" >&2; fi
    return 1
  fi
}

# Recompile every *.yaml.jinja file that (transitively) imports $1.
#
# While the dependent chain is being recompiled, a "$changed.recompiling"
# marker file exists alongside the changed file so it's obvious a multi-file
# recompile is in progress. Once done, the marker is removed; a
# "$changed.recompile-errors.log" file is left behind if any dependent failed
# to compile, or removed if they all succeeded.
recompile_dependents() {
  local changed="$1"
  local dependent
  local marker="$changed.recompiling"
  local error_log="$changed.recompile-errors.log"
  local any_dependents=0
  local had_error=0

  while IFS= read -r dependent; do
    [ -z "$dependent" ] && continue
    if [ "$any_dependents" -eq 0 ]; then
      any_dependents=1
      echo "Recompiling dependents of $changed..." > "$marker"
    fi
    echo "$changed changed, recompiling dependent: $dependent"
    if ! compile "$(dirname "$dependent")/" "$(basename "$dependent")"; then
      had_error=1
    fi
  done < <(python3 "$JINJA2CONFIG_DIR/find_dependents.py" "$changed" "$HASS_CONFIG_DIR")

  if [ "$any_dependents" -eq 1 ]; then
    if [ "$had_error" -eq 1 ]; then
      echo "One or more dependents of $changed failed to compile, see $error_log"
      echo "One or more dependents of $changed failed to compile" > "$error_log"
    else
      rm -f "$error_log"
    fi
    rm -f "$marker"
  fi
}

# Handle a single inotify event: "$1"=directory "$2"=event "$3"=file.
handle_event() {
  local DIRECTORY="$1" EVENT="$2" FILE="$3"
  # Watch every *.jinja (partials included), but skip generated side-files.
  if [[ "$FILE" != *.jinja ]]; then return; fi

  case $EVENT in
    MODIFY*|CREATE*|MOVED_TO*)
      # *.yaml.jinja compiles to its own .yaml; plain partials do not.
      if [[ "$FILE" == *.yaml.jinja ]]; then compile "$DIRECTORY" "$FILE"; fi
      recompile_dependents "$DIRECTORY$FILE";;
    DELETE*|MOVED_FROM*)
      if [[ "$FILE" == *.yaml.jinja ]]; then remove "$DIRECTORY" "$FILE"; fi
      recompile_dependents "$DIRECTORY$FILE";;
  esac
}

main() {
  if ! type j2 > /dev/null 2>&1; then
    echo "jinjanator must be installed: pip install jinjanator (https://github.com/kpfleming/jinjanator)"
    sleep 1
    exit 1
  fi
  if ! type prettier > /dev/null 2>&1; then
    echo "Prettier must be installed: apt-get install nodejs npm && npm install -g prettier"
    sleep 1
    exit 1
  fi

  HASS_CONFIG_DIR=$(bashio::config 'config_dir')

  echo "Compiling Jinja templates to YAML: $HASS_CONFIG_DIR/**/*.yaml.jinja"
  inotifywait -q -m -r -e modify,delete,create,move "$HASS_CONFIG_DIR" | while read DIRECTORY EVENT FILE; do
    handle_event "$DIRECTORY" "$EVENT" "$FILE"
    sleep 0.5
  done

  sleep 1
}

# Only start watching when executed directly; tests source this file to reach
# the functions above without launching inotifywait.
if [[ "${BASH_SOURCE[0]}" == "${0}" ]]; then
  main "$@"
fi
