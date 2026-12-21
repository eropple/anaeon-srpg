#!/usr/bin/env bash
# Install the native toolchain: the CMake, Ninja and official LLVM release that
# mise.toml pins, then the vcpkg commit that vcpkg.json names in its
# builtin-baseline, with its binary, under tmp/native/vcpkg.
#
# Usage from any directory: bash scripts/bootstrap-native.sh
# Source scripts/native-env.sh in the shell that builds afterwards.
#
# Host prerequisites: Git, mise and Python 3, plus curl, zip, unzip and tar for
# vcpkg's own bootstrap (macOS ships them), with HTTPS access to github.com.
# Nothing is installed outside this checkout's ignored tmp/ and mise's data
# directory.
set -euo pipefail

root=$(cd -- "$(dirname -- "$0")/.." && pwd -P)
native="$root/tmp/native"
vcpkg_root="$native/vcpkg"
vcpkg_url=https://github.com/microsoft/vcpkg.git

fail() {
    echo "bootstrap-native: $*" >&2
    exit 1
}

# Re-run a command whose network connection may drop part-way.
retry() {
    local attempts=$1
    shift
    local attempt
    for ((attempt = 1; attempt <= attempts; attempt++)); do
        "$@" && return 0
        ((attempt < attempts)) || return 1
        echo "bootstrap-native: attempt $attempt of $attempts at '$1' failed, retrying in $((attempt * 5))s" >&2
        sleep $((attempt * 5))
    done
}

# Report a tool's version, failing unless it matches the pinned string.
check_version() {
    local tool=$1 expected=$2 actual
    actual=$("$tool" --version 2>&1) || fail "$tool does not run"
    actual=$(head -2 <<<"$actual" | tr '\n' ' ')
    [[ "$actual" == *"$expected"* ]] || fail "$tool reports '$actual' but $expected is pinned"
    printf '   %-13s %s\n' "$tool" "$actual"
}

cd "$root"
for tool in mise git python3 curl zip unzip tar; do
    command -v "$tool" >/dev/null 2>&1 || fail "'$tool' must be on PATH"
done
curl --fail --silent --head --max-time 20 --output /dev/null https://github.com/ \
    || fail "cannot reach https://github.com; check the network connection or proxy settings"

[[ -f vcpkg.json ]] || fail "vcpkg.json is missing, so there is no vcpkg commit to check out"
vcpkg_commit=$(python3 -c 'import json; print(json.load(open("vcpkg.json"))["builtin-baseline"])' 2>/dev/null) \
    || fail "vcpkg.json has no builtin-baseline"
[[ "$vcpkg_commit" =~ ^[0-9a-f]{40}$ ]] || fail "vcpkg.json builtin-baseline '$vcpkg_commit' is not a full commit SHA"
llvm_version=$(mise config get 'tools.http:llvm.version' 2>/dev/null) || fail "mise.toml does not pin http:llvm"

echo "==> Installing CMake, Ninja and LLVM $llvm_version with mise"
mise install --yes cmake ninja http:llvm

echo "==> Checking out vcpkg $vcpkg_commit in tmp/native/vcpkg"
mkdir -p "$vcpkg_root"
if [[ ! -d "$vcpkg_root/.git" ]]; then
    git init --quiet "$vcpkg_root"
    git -C "$vcpkg_root" remote add origin "$vcpkg_url"
fi
if [[ "$(git -C "$vcpkg_root" rev-parse HEAD 2>/dev/null)" != "$vcpkg_commit" ]]; then
    [[ -z "$(git -C "$vcpkg_root" status --porcelain --untracked-files=no)" ]] \
        || fail "tmp/native/vcpkg has local modifications; delete it and run again"
    if ! git -C "$vcpkg_root" cat-file -e "$vcpkg_commit^{commit}" 2>/dev/null; then
        # GitHub serves any commit by its full SHA, so the pin needs no tag or
        # branch that could move underneath it.
        retry 3 git -C "$vcpkg_root" fetch --quiet --depth 1 origin "$vcpkg_commit"
    fi
    git -C "$vcpkg_root" checkout --quiet --detach "$vcpkg_commit"
fi

# vcpkg's bootstrap downloads the prebuilt binary that matches this commit,
# checks its hash and replaces any older one, so it is safe to repeat.
echo "==> Bootstrapping the vcpkg binary"
bash "$vcpkg_root/bootstrap-vcpkg.sh" -disableMetrics

# shellcheck source=scripts/native-env.sh
source scripts/native-env.sh

echo "==> Verifying"
check_version cmake "$(mise config get tools.cmake)"
check_version ninja "$(mise config get tools.ninja)"
for tool in clang clang++ clang-tidy clang-format clangd; do
    check_version "$tool" "$llvm_version"
done

mkdir -p "$native/verify"
cat >"$native/verify/sanitizers.cpp" <<'EOF'
// Links the AddressSanitizer and UndefinedBehaviorSanitizer runtimes.
#include <cstdio>

int main()
{
    std::puts("sanitizers linked and running");
}
EOF
"$CXX" -std=c++20 -fsanitize=address,undefined -fno-omit-frame-pointer \
    "$native/verify/sanitizers.cpp" -o "$native/verify/sanitizers" \
    || fail "clang++ cannot link the sanitizer runtimes"
"$native/verify/sanitizers" || fail "the sanitizer smoke test failed"

echo "==> Ready"
printf '   %-13s %s\n' LLVM "$LLVM_ROOT" CMake "$(command -v cmake)" Ninja "$(command -v ninja)" vcpkg "$VCPKG_ROOT"
