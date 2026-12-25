# Multi-architecture manifest digests, resolved 2026-12-23.
FROM node:26-bookworm-slim@sha256:91800df00693b328158b9ed5ed77eb28d63afdba500fed37789eed57dc17e214 AS frontend
WORKDIR /build
COPY frontend/package.json frontend/package-lock.json frontend/.node-version ./
RUN test "$(node --version)" = "v$(cat .node-version)" && npm ci
COPY frontend/ ./
RUN npm run build

FROM rust:1.100.1-bookworm@sha256:ee8a3230f0354f37138a93947f3e75893448215e160623e125340aa2da114b1d AS backend
WORKDIR /build
COPY backend/Cargo.toml backend/Cargo.lock backend/rust-toolchain.toml ./
COPY backend/src ./src
COPY backend/migrations ./migrations
# Native amd64/arm64 builds: Rust's bundled musl CRT, auditable crate metadata.
ARG TARGETARCH
RUN apt-get update && apt-get install -y --no-install-recommends musl-tools binutils && rm -rf /var/lib/apt/lists/*
RUN cargo install --locked --version 0.7.8 cargo-auditable
RUN set -eu; \
    case "$TARGETARCH" in amd64) target=x86_64-unknown-linux-musl ;; arm64) target=aarch64-unknown-linux-musl ;; *) exit 1 ;; esac; \
    rustup target add "$target"; \
    ccvar="CC_$(printf '%s' "$target" | tr '-' '_')"; \
    env "$ccvar=musl-gcc" RUSTFLAGS="-C target-feature=+crt-static -C link-self-contained=yes" cargo auditable build --release --locked --target "$target"; \
    binary="target/$target/release/preservation-observatory"; \
    readelf -W -h "$binary" > /tmp/elf-header; \
    readelf -W -l "$binary" > /tmp/elf-program; \
    readelf -W -d "$binary" > /tmp/elf-dynamic; \
    readelf -W -S "$binary" > /tmp/elf-sections; \
    grep -Eq 'Type:.*DYN' /tmp/elf-header; \
    if grep -q INTERP /tmp/elf-program || grep -q NEEDED /tmp/elf-dynamic; then echo "Unexpected dynamic dependency" >&2; exit 1; fi; \
    grep -Fq '.dep-v0' /tmp/elf-sections; \
    mkdir /runtime; cp "$binary" /runtime/preservation-observatory; \
    { rustc --version --verbose; cargo auditable --version; echo "Rust target: $target"; \
      echo "C build tools (not the bundled Rust libc):"; dpkg-query -W musl musl-dev musl-tools; \
      echo "Bundled libc and CRT hashes:"; find "$(rustc --print target-libdir --target "$target")" -type f \( -name 'libc.a' -o -name 'libunwind.a' -o -name '*crt*.o' \) -exec sha256sum {} +; \
      echo "Application binary hash:"; sha256sum /runtime/preservation-observatory; } > /runtime/runtime-provenance.txt

FROM scratch
COPY --from=backend /etc/ssl/certs/ca-certificates.crt /etc/ssl/certs/ca-certificates.crt
COPY --from=backend /runtime/preservation-observatory /usr/local/bin/preservation-observatory
COPY --from=frontend /build/dist /app/frontend
COPY --from=backend /runtime/runtime-provenance.txt /app/runtime-provenance.txt
WORKDIR /app
ENV FRONTEND_DIR=/app/frontend DATASET_DIR=/dataset BIND_ADDR=0.0.0.0:8080
USER 10001:10001
EXPOSE 8080
ENTRYPOINT ["/usr/local/bin/preservation-observatory"]
CMD ["serve"]
