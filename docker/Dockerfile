# Pinned toolchains for langbench: every language the benchmark compares, at fixed versions,
# so anyone can build and test in the same environment. Model-written code is built and run in here.
#
#   docker build -t langbench-toolchains:2026.12 docker/
#
# The Go, Rust and Zig archives are checked against a pinned SHA-256; GCC comes from Debian trixie. Supports linux/amd64 and linux/arm64.

FROM python:3.12.16-slim-trixie

ARG TARGETARCH

ARG GO_VERSION=1.27.5
ARG GO_SHA256_AMD64=174b28eaedab04ef98bf14ee72d24122d14f66fcde618c76028b61d9f88fff91
ARG GO_SHA256_ARM64=6646f0fca41f88090aef3ebbfc2b93a80b33c329f16f8a140302809eea0ebbdb

ARG RUST_VERSION=1.100.0
ARG RUST_SHA256_AMD64=98ee6bec240e1cfe944f17e7092412dc5ef6e008484bb668c6936d35a7d15acd
ARG RUST_SHA256_ARM64=a21f6a21818df07c1e2e7addb570af5444b3fa9dd61e3a207f4fb1c5a5e665c9

ARG ZIG_VERSION=0.17.1
ARG ZIG_SHA256_AMD64=3581863e3cbcfd0fce0efc682ce7e9e93da96668a977791d356a26d2a7e9b17a
ARG ZIG_SHA256_ARM64=a1546d5646eb184437918d6635ca6b762a0e889eac09cef720ee7a1ed3fe7795

# C and C++: GCC from Debian trixie (cc / c++ are gcc / g++).
RUN apt-get update \
 && apt-get install -y --no-install-recommends build-essential ca-certificates curl xz-utils \
 && rm -rf /var/lib/apt/lists/*

RUN set -eux; \
    arch="${TARGETARCH:-$(dpkg --print-architecture)}"; \
    case "$arch" in \
      amd64) go_arch=amd64; go_sum=$GO_SHA256_AMD64; rust_target=x86_64-unknown-linux-gnu; rust_sum=$RUST_SHA256_AMD64; zig_arch=x86_64; zig_sum=$ZIG_SHA256_AMD64 ;; \
      arm64) go_arch=arm64; go_sum=$GO_SHA256_ARM64; rust_target=aarch64-unknown-linux-gnu; rust_sum=$RUST_SHA256_ARM64; zig_arch=aarch64; zig_sum=$ZIG_SHA256_ARM64 ;; \
      *) echo "unsupported architecture: $arch" >&2; exit 1 ;; \
    esac; \
    cd /tmp; \
    # Go
    curl -fsSL -o go.tgz "https://go.dev/dl/go${GO_VERSION}.linux-${go_arch}.tar.gz"; \
    echo "${go_sum}  go.tgz" | sha256sum -c -; \
    tar -C /usr/local -xzf go.tgz; \
    # Rust: rustc + std only (the benchmark builds single files with rustc, no Cargo)
    curl -fsSL -o rust.tar.xz "https://static.rust-lang.org/dist/rust-${RUST_VERSION}-${rust_target}.tar.xz"; \
    echo "${rust_sum}  rust.tar.xz" | sha256sum -c -; \
    tar -xJf rust.tar.xz; \
    "./rust-${RUST_VERSION}-${rust_target}/install.sh" --prefix=/usr/local --components="rustc,rust-std-${rust_target}"; \
    # Zig
    curl -fsSL -o zig.tar.xz "https://ziglang.org/download/${ZIG_VERSION}/zig-${zig_arch}-linux-${ZIG_VERSION}.tar.xz"; \
    echo "${zig_sum}  zig.tar.xz" | sha256sum -c -; \
    mkdir -p /opt/zig; \
    tar -C /opt/zig --strip-components=1 -xJf zig.tar.xz; \
    rm -rf /tmp/*

# Caches live in the image and are world-writable, so the benchmark can run as the host user's uid.
ENV PATH=/usr/local/go/bin:/opt/zig:$PATH \
    HOME=/tmp \
    GOTOOLCHAIN=local \
    GOCACHE=/var/cache/langbench/go-build \
    GOPATH=/var/cache/langbench/gopath \
    ZIG_GLOBAL_CACHE_DIR=/var/cache/langbench/zig \
    LANGBENCH_IN_CONTAINER=1

# Warm the build caches once (Go's std build, Zig's compiler_rt and std), so the first build in a
# run isn't minutes slower than the rest.
RUN set -eux; \
    mkdir -p /var/cache/langbench /tmp/warm; cd /tmp/warm; \
    printf 'package main\nimport ("bufio"; "fmt"; "os"; "sort"; "strings"; "container/heap"; "math/big")\nvar _ heap.Interface\nvar _ = big.NewInt\nfunc main() { w := bufio.NewWriter(os.Stdout); defer w.Flush(); s := []string{"b", "a"}; sort.Strings(s); fmt.Fprintln(w, strings.Join(s, " ")) }\n' > main.go; \
    CGO_ENABLED=0 go build -trimpath -o prog main.go && ./prog; \
    printf 'const std = @import("std");\npub fn main(init: std.process.Init) !void {\n    var buf: [64]u8 = undefined;\n    var w = std.Io.File.stdout().writer(init.io, &buf);\n    try w.interface.print("{d}\\n", .{42});\n    try w.interface.flush();\n}\n' > main.zig; \
    zig build-exe main.zig -O ReleaseSafe -femit-bin=prog && ./prog; \
    printf 'fn main() { println!("ok"); }\n' > main.rs && rustc --edition 2024 -O -C overflow-checks=on -o prog main.rs && ./prog; \
    printf '#include <stdio.h>\nint main(void){puts("ok");}\n' > main.c && cc -std=c17 -O2 -Wall -o prog main.c -lm && ./prog; \
    printf '#include <bits/stdc++.h>\nint main(){std::puts("ok");}\n' > main.cpp && c++ -std=c++20 -O2 -Wall -o prog main.cpp && ./prog; \
    rm -rf /tmp/warm; \
    chmod -R a+rwX /var/cache/langbench

WORKDIR /tmp
CMD ["sleep", "infinity"]
