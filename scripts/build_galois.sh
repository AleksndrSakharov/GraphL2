#!/usr/bin/env bash
set -euo pipefail

root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
revision=b67f94206a8c47fd414446621f6633a31c49fd98
src_dir="${SRC_DIR:-$root/.work/Galois-$revision}"
build_dir="${BUILD_DIR:-$root/.work/build}"
jobs="${JOBS:-4}"
archive="$root/.work/galois-$revision.tar.gz"

if [[ ! -f "$src_dir/CMakeLists.txt" ]]; then
    mkdir -p -- "$root/.work"
    if [[ ! -f "$archive" ]]; then
        curl --fail --location --retry 4 --retry-all-errors --connect-timeout 10 \
            "https://codeload.github.com/IntelligentSoftwareSystems/Galois/tar.gz/$revision" \
            --output "$archive.part"
        mv -- "$archive.part" "$archive"
    fi
    tar -tzf "$archive" >/dev/null
    mkdir -p -- "$src_dir"
    tar -xzf "$archive" --strip-components=1 -C "$src_dir"
fi

llvm_args=()
if [[ -n "${LLVM_DIR:-}" ]]; then
    llvm_args+=("-DLLVM_DIR=$LLVM_DIR")
elif [[ -d /usr/lib/llvm-14/lib/cmake/llvm ]]; then
    llvm_args+=("-DLLVM_DIR=/usr/lib/llvm-14/lib/cmake/llvm")
fi

cmake -S "$src_dir" -B "$build_dir" -DCMAKE_BUILD_TYPE=Release \
    -DBUILD_TESTING=OFF "${llvm_args[@]}"
cmake --build "$build_dir" --target triangle-counting-cpu graph-convert --parallel "$jobs"
printf 'Triangle counting binary: %s\n' \
    "$build_dir/lonestar/analytics/cpu/triangle-counting/triangle-counting-cpu"
