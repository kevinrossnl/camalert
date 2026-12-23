#!/bin/sh
# Makes the image of the CI round on this computer:   sh tests/farm/ci/build.sh FARM RECEIVER TAG
#
#   FARM       folder with a clone of the test farm; its last commit goes in
#   RECEIVER   the rootfs.tar.bz2 of the image of a receiver
#   TAG        the tag in .forgejo/workflows/testfarm.yml; take a new one for every change, so that older branches
#              keep the image that they were made for
set -eu
here=$(cd "$(dirname "$0")" && pwd)
farm=${1:?folder of the test farm} receiver=${2:?rootfs.tar.bz2 of a receiver} tag=${3:?tag}
context=$(mktemp -d)
trap 'rm -rf "$context"' EXIT
mkdir "$context/farm"
git -C "$farm" archive HEAD | tar -x -C "$context/farm"
cp "$receiver" "$context/receiver.tar.bz2"
docker build --memory=4g --tag "camalert-farm-ci:$tag" --file "$here/Dockerfile" "$context"
