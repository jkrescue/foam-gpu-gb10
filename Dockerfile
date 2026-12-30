FROM nvidia/cuda:13.0.2-base-ubuntu24.04@sha256:2ab6381d970b211fb93853796dc6707eb8a72575a375c422b17cf4d8b2641701 AS deps
RUN test "$(dpkg --print-architecture)" = arm64 && \
    rm -f /etc/apt/sources.list.d/cuda*.list && \
    apt-get -o Acquire::Retries=3 update && \
    DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
      libopenmpi3t64 openmpi-bin libfftw3-double3 libptscotch-7.0 libscotch-7.0 \
      libreadline8t64 libgomp1 libnss-wrapper zlib1g && \
    rm -rf /var/lib/apt/lists/*

FROM deps
LABEL org.opencontainers.image.title="foam-gpu-gb10" \
      org.opencontainers.image.source="https://github.com/jkrescue/foam-gpu-gb10" \
      org.opencontainers.image.version="v2612-r1" \
      org.opencontainers.image.description="Unofficial GB10 build of OpenCFD v2612. See /opt/foam/src/NOTICE.md for component licenses."
ENV NVIDIA_DRIVER_CAPABILITIES=compute,utility
COPY payload/ /opt/foam/
COPY scripts/ /opt/foam/src/scripts/
COPY docker/ /opt/foam/src/docker/
COPY Dockerfile LICENSE NOTICE.md BUILD.md .dockerignore /opt/foam/src/
RUN install -m 755 /opt/foam/src/docker/foam-gpu /usr/local/bin/foam-gpu && \
    install -m 755 /opt/foam/src/docker/validate /opt/foam/validate && \
    mkdir /work && chmod 1777 /work
WORKDIR /work
USER 1000:1000
ENTRYPOINT ["/usr/local/bin/foam-gpu"]
CMD ["--help"]
