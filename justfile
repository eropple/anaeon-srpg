solution := "Anaeon.slnx"

# List the repository's supported operations.
default:
    @just --list

# Install only the build tools and restore the locked graph.
setup:
    mise install just dotnet
    just _restore

# Install the optional C# language server for editors and agents.
setup-lsp:
    mise exec dotnet dotnet:csharp-ls -- csharp-ls --version

# Restore and build the Release solution.
build: _restore _build

# Build Release and run the tests; fail if none are discovered.
test: build _test

# Run the same dependency, formatting, build and test checks as CI.
check: _restore _format-check _build _test

# Apply formatter fixes to the source.
fmt: _restore
    bash scripts/dotnet.sh format {{solution}} --no-restore --severity info

# Run the temporary interactive development client.
run-tui: build
    bash scripts/dotnet.sh run --project src/Anaeon.Tui/Anaeon.Tui.csproj -c Release --no-build --no-restore

# Regenerate lock files after intentionally changing package references.
update-locks:
    bash scripts/dotnet.sh restore {{solution}} --force-evaluate -p:RestoreLockedMode=false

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

[private]
_restore:
    bash scripts/dotnet.sh restore {{solution}} --locked-mode

[private]
_format-check:
    bash scripts/dotnet.sh format {{solution}} --no-restore --severity info --verify-no-changes

[private]
_build:
    bash scripts/dotnet.sh build {{solution}} -c Release --no-restore -warnaserror

[private]
_test:
    bash scripts/dotnet.sh test {{solution}} -c Release --no-build --no-restore --settings tests/vstest.runsettings
