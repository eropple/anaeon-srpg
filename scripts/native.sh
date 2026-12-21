#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
case ${1:-} in
    setup|check|build|test|sanitize|fmt) ;;
    *) echo 'Use just setup, check, build, test, sanitize or fmt.' >&2; exit 2 ;;
esac
source scripts/native-env.sh
shopt -s nullglob
export VCPKG_DEFAULT_BINARY_CACHE="$PWD/tmp/native/cache"
mkdir -p "$VCPKG_DEFAULT_BINARY_CACHE"
preset=release
if [[ $1 == sanitize ]]; then preset=sanitize; fi
sources=(src/*/*.cpp tests/*/*.cpp)
if (( ${#sources[@]} == 0 )); then echo 'No native sources found.' >&2; exit 1; fi
files=(include/Anaeon/*.hpp "${sources[@]}")
case $1 in
    fmt) exec clang-format -i "${files[@]}" ;;
    check) clang-format --dry-run --Werror "${files[@]}" ;;
esac
cmake --preset "$preset"
if [[ $1 == setup ]]; then exit 0; fi
cmake --build --preset "$preset"
if [[ $1 == build ]]; then exit 0; fi
ctest --preset "$preset" --no-tests=error
if [[ $1 == check ]]; then
    clang-tidy -p tmp/build/release "${sources[@]}"
    # Check compilation database and parsing, not experimental refactoring actions.
    clangd --check="${sources[0]}" --tweaks=none --log=error
fi
