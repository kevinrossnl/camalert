# The image in which the CI round runs (.forgejo/workflows/testfarm.yml). Made by hand on the computer of the runner,
# with build.sh next to this file; it is never pushed to a registry, because it holds the image of a receiver.
FROM docker:27-cli AS docker

FROM python:3.13-slim-trixie
RUN apt-get update -qq \
    && apt-get install -y -qq --no-install-recommends git nodejs ca-certificates \
    && rm -rf /var/lib/apt/lists/*
COPY --from=docker /usr/local/bin/docker /usr/local/bin/docker
COPY --from=docker /usr/local/libexec/docker/cli-plugins/docker-buildx /usr/local/libexec/docker/cli-plugins/docker-buildx
COPY farm /opt/farm
RUN pip install --no-cache-dir --root-user-action=ignore /opt/farm pillow==12.0.0
COPY receiver.tar.bz2 /opt/receiver/rootfs.tar.bz2
ENV CAMALERT_FARM_IMAGE=/opt/receiver/rootfs.tar.bz2
