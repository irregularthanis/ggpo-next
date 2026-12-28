FROM ubuntu:24.04

ARG DEBIAN_FRONTEND=noninteractive

RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        binutils \
        build-essential \
        ca-certificates \
        clang \
        libclang-rt-18-dev \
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
