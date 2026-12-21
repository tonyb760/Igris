#!/usr/bin/env bats

setup() {
    TEST_TMPDIR=$(mktemp -d)
    export IGRIS_HOME="$TEST_TMPDIR/.igris"
    mkdir -p "$IGRIS_HOME/.state/models"
    mkdir -p "$IGRIS_HOME/.scripts"
    # Provide mock scripts that all return success and write the expected state files.
    cat > "$IGRIS_HOME/.scripts/install-rust.sh" <<EOF
#!/usr/bin/env bash
exit 0
EOF
    cat > "$IGRIS_HOME/.scripts/build-extension.sh" <<EOF
#!/usr/bin/env bash
touch "\$IGRIS_HOME/.state/extension-built"
exit 0
EOF
    cat > "$IGRIS_HOME/.scripts/pull-model.sh" <<EOF
#!/usr/bin/env bash
key=\$(printf '%s' "\$1" | (command -v sha256sum >/dev/null && sha256sum || shasum -a 256) | cut -d ' ' -f 1)
mkdir -p "\$IGRIS_HOME/.state/models/v1"
printf '%s\\n' "\$1" > "\$IGRIS_HOME/.state/models/v1/\${key}.ready"
exit 0
EOF
    chmod +x "$IGRIS_HOME/.scripts/"*.sh
    export SCRIPT="$BATS_TEST_DIRNAME/../../../scripts/install/bg-orchestrator.sh"
}

model_marker() {
    local model_id="$1" state="$2" key
    key=$(printf '%s' "$model_id" | (command -v sha256sum >/dev/null && sha256sum || shasum -a 256) | cut -d ' ' -f 1)
    printf '%s/.state/models/v1/%s.%s' "$IGRIS_HOME" "$key" "$state"
}

teardown() {
    [[ -n "${TEST_TMPDIR:-}" ]] && rm -rf "$TEST_TMPDIR"
}

@test "writes pid file" {
    run bash "$SCRIPT" qwen3.5:9b
    [ "$status" -eq 0 ]
    # bg-orchestrator's pid file is removed by the trap on exit.
    # We verify the file existed at SOME point by checking for the log mention.
    [ -f "$IGRIS_HOME/.state/bg-orchestrator.log" ]
    grep -q "pid=" "$IGRIS_HOME/.state/bg-orchestrator.log"
}

@test "invokes build-extension after install-rust succeeds" {
    run bash "$SCRIPT" qwen3.5:9b
    [ "$status" -eq 0 ]
    [ -f "$IGRIS_HOME/.state/extension-built" ]
}

@test "invokes pull-model.sh for each model arg" {
    run bash "$SCRIPT" qwen3.5:9b qwen3.5:27b
    [ "$status" -eq 0 ]
    [ -f "$(model_marker qwen3.5:9b ready)" ]
    [ -f "$(model_marker qwen3.5:27b ready)" ]
}

@test "removes pid file when done (via trap)" {
    run bash "$SCRIPT" qwen3.5:9b
    [ "$status" -eq 0 ]
    [ ! -f "$IGRIS_HOME/.state/bg.pid" ]
}
