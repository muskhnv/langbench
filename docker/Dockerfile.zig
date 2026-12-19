# The benchmark image with another Zig release; everything else is unchanged.
# Used to test whether Zig failures come from the language or from its latest release.
#
#   docker build -t langbench-toolchains:2026.12-zig0.15.2 -f docker/Dockerfile.zig docker/
#
# For another release, pass ZIG_VERSION and both checksums from https://ziglang.org/download/index.json

FROM langbench-toolchains:2026.12

ARG TARGETARCH
ARG ZIG_VERSION=0.15.2
ARG ZIG_SHA256_AMD64=02aa270f183da276e5b5920b1dac44a63f1a49e55050ebde3aecc9eb82f93239
ARG ZIG_SHA256_ARM64=958ed7d1e00d0ea76590d27666efbf7a932281b3d7ba0c6b01b0ff26498f667f

RUN set -eux; \
    case "${TARGETARCH:-$(dpkg --print-architecture)}" in \
      amd64) arch=x86_64; sum=$ZIG_SHA256_AMD64 ;; \
      arm64) arch=aarch64; sum=$ZIG_SHA256_ARM64 ;; \
      *) echo "unsupported architecture" >&2; exit 1 ;; \
    esac; \
    cd /tmp; \
    curl -fsSL -o zig.tar.xz "https://ziglang.org/download/${ZIG_VERSION}/zig-${arch}-linux-${ZIG_VERSION}.tar.xz"; \
    echo "${sum}  zig.tar.xz" | sha256sum -c -; \
    rm -rf /opt/zig /var/cache/langbench/zig; \
    mkdir -p /opt/zig /var/cache/langbench/zig /tmp/warm; \
    tar -C /opt/zig --strip-components=1 -xJf zig.tar.xz; \
    cd /tmp/warm; \
    printf 'const std = @import("std");\npub fn main() void {\n    std.debug.print("ok\\n", .{});\n}\n' > main.zig; \
    zig build-exe main.zig -O ReleaseSafe -femit-bin=prog && ./prog; \
    rm -rf /tmp/*; \
    chmod -R a+rwX /var/cache/langbench
