#!/usr/bin/env bash
set -euo pipefail

root=$(cd -- "$(dirname -- "$0")/.." && pwd -P)
scratch="$root/tmp/dotnet"
mkdir -p "$scratch/temp" "$scratch/cli" "$scratch/nuget-scratch"
export TMPDIR="$scratch/temp" TMP="$scratch/temp" TEMP="$scratch/temp"
export DOTNET_CLI_HOME="$scratch/cli" NUGET_SCRATCH="$scratch/nuget-scratch"
export DOTNET_CLI_TELEMETRY_OPTOUT=1 DOTNET_GENERATE_ASPNET_CERTIFICATE=false DOTNET_NOLOGO=1

cd "$root"
exec mise exec dotnet -- dotnet "$@"
