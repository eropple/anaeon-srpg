#!/usr/bin/env bash
# Put the native toolchain on PATH for this shell: the CMake, Ninja and LLVM
# release that mise.toml pins, and the vcpkg checkout under tmp/native. Run
# scripts/bootstrap-native.sh first, then source this from the repository root:
#
#     source scripts/native-env.sh
#
# Exports PATH, CC, CXX, VCPKG_ROOT and LLVM_ROOT. CC and CXX are absolute
# paths to the pinned clang binaries, so builds cannot fall back to GCC.

if [[ "${BASH_SOURCE[0]}" == "$0" ]]; then
    echo "native-env: source this script instead of running it: source scripts/native-env.sh" >&2
    exit 1
fi

native_env_root=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)
native_env_vcpkg="$native_env_root/tmp/native/vcpkg"

native_env_fail() {
    echo "native-env: $*" >&2
    return 1
}

# Print the path mise resolves an executable to. Each backend lays its files
# out differently, so this is the only reliable way to find them.
native_env_which() {
    local path
    if ! path=$(cd "$native_env_root" && mise which "$1" 2>/dev/null) || [[ ! -x "$path" ]]; then
        native_env_fail "$1 is not installed; run bash scripts/bootstrap-native.sh"
        return 1
    fi
    printf '%s\n' "$path"
}

if ! command -v mise >/dev/null 2>&1; then
    native_env_fail "mise is not on PATH"
    return 1
fi
native_env_clang=$(native_env_which clang) || return 1
native_env_clangxx=$(native_env_which clang++) || return 1
native_env_cmake=$(native_env_which cmake) || return 1
native_env_ninja=$(native_env_which ninja) || return 1

# The vcpkg checkout must sit at the commit the manifest names; anything else
# would build against a different set of ports than vcpkg.json describes.
native_env_baseline=$(cd "$native_env_root" && python3 -c 'import json; print(json.load(open("vcpkg.json"))["builtin-baseline"])' 2>/dev/null) \
    || native_env_baseline=""
if [[ -z "$native_env_baseline" || ! -x "$native_env_vcpkg/vcpkg" \
    || "$(git -C "$native_env_vcpkg" rev-parse HEAD 2>/dev/null)" != "$native_env_baseline" ]]; then
    native_env_fail "tmp/native/vcpkg is not at vcpkg.json's builtin-baseline; run bash scripts/bootstrap-native.sh"
    return 1
fi

# Drop earlier copies of a directory so that sourcing this script again leaves
# PATH unchanged.
native_env_drop() {
    local IFS=: entry kept=()
    for entry in $PATH; do
        [[ "$entry" != "$1" ]] && kept+=("$entry")
    done
    PATH="${kept[*]}"
}

export LLVM_ROOT=$(dirname "$(dirname "$native_env_clang")")
export VCPKG_ROOT="$native_env_vcpkg"
export CC="$native_env_clang"
export CXX="$native_env_clangxx"
native_env_llvm_bin=$(dirname "$native_env_clang")
native_env_cmake_bin=$(dirname "$native_env_cmake")
native_env_ninja_bin=$(dirname "$native_env_ninja")
for native_env_dir in "$native_env_llvm_bin" "$native_env_cmake_bin" "$native_env_ninja_bin" "$VCPKG_ROOT"; do
    native_env_drop "$native_env_dir"
done
export PATH="$native_env_llvm_bin:$native_env_cmake_bin:$native_env_ninja_bin:$VCPKG_ROOT:$PATH"

unset native_env_root native_env_vcpkg native_env_baseline native_env_clang native_env_clangxx native_env_cmake native_env_ninja
unset native_env_llvm_bin native_env_cmake_bin native_env_ninja_bin native_env_dir
unset -f native_env_fail native_env_which native_env_drop
