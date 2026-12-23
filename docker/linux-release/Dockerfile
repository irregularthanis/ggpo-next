# Release image for the Linux SDK. Ubuntu 22.04 supplies glibc 2.35, the
# package's ceiling (embedder support plan, D6): a library built here runs on
# Ubuntu 22.04, Debian 12, Mint 21, SteamOS and anything newer. The
# compatibility lanes keep building on docker/linux (Ubuntu 24.04).
FROM ubuntu:22.04

ARG DEBIAN_FRONTEND=noninteractive

RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        binutils \
        build-essential \
        ca-certificates \
        cmake \
        cpio \
        file \
        git \
        libsdl2-dev \
        ninja-build \
        python3 \
        rpm \
    && rm -rf /var/lib/apt/lists/*

ENV HOME=/tmp

WORKDIR /src
