# List supported operations.
default:
    @just --list

# Install pinned tools and configure the Release build.
setup:
    bash scripts/bootstrap-native.sh
    bash scripts/native.sh setup

# Compile the library and tests.
build:
    bash scripts/native.sh build

# Build and run the headless suite.
test:
    bash scripts/native.sh test

# Check formatting, build, test, run clang-tidy and smoke-test clangd.
check:
    bash scripts/native.sh check

# Apply clang-format to native sources.
fmt:
    bash scripts/native.sh fmt

# Rebuild and test with AddressSanitizer and UndefinedBehaviorSanitizer.
sanitize:
    bash scripts/native.sh sanitize

# Inspect the local merge lock and any unfinished attempt.
merge-lock-status:
    python3 scripts/merge_lock.py status

# Test the local merge coordinator in disposable repositories.
merge-lock-test:
    python3 scripts/test_merge_lock.py

# After explicit approval, squash, check and commit locally on primary main.
merge-local source_sha message:
    python3 scripts/merge_lock.py merge {{quote(source_sha)}} -- {{quote(message)}}

# After explicit recovery approval, clear the matching interrupted attempt.
merge-lock-clear attempt_id:
    python3 scripts/merge_lock.py clear {{quote(attempt_id)}}
