#!/usr/bin/env bash
# Install the verified release in this checkout only. No global tools change.
set -euo pipefail
version=8.30.1
case "$(uname -s)-$(uname -m)" in
    Darwin-arm64) platform=darwin_arm64; digest=b40ab0ae55c505963e365f271a8d3846efbc170aa17f2607f13df610a9aeb6a5 ;;
    Darwin-x86_64) platform=darwin_x64; digest=dfe101a4db2255fc85120ac7f3d25e4342c3c20cf749f2c20a18081af1952709 ;;
    Linux-x86_64) platform=linux_x64; digest=551f6fc83ea457d62a0d98237cbad105af8d557003051f41f3e7ca7b3f2470eb ;;
    Linux-aarch64) platform=linux_arm64; digest=e4a487ee7ccd7d3a7f7ec08657610aa3606637dab924210b3aee62570fb4b080 ;;
    *) echo "Unsupported Gitleaks platform" >&2; exit 1 ;;
esac
mkdir -p .cache
archive=".cache/gitleaks_${version}_${platform}.tar.gz"
url="https://github.com/gitleaks/gitleaks/releases/download/v$version/${archive##*/}"
curl --fail --silent --show-error --location --proto '=https' "$url" -o "$archive"
echo "$digest  $archive" | shasum -a 256 -c -
tar -xzf "$archive" -C .cache gitleaks
.cache/gitleaks version
