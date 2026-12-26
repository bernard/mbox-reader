#!/bin/sh
set -eu
cd "$(dirname "$0")"
if [ "$(uname -s)" != Linux ]; then
    echo 'Run this script on Linux.' >&2
    exit 1
fi
"${PYTHON:-python3}" -m venv .venv
. .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python -m unittest -v
sh build.sh
QT_QPA_PLATFORM=offscreen "./dist/Mbox Reader/Mbox Reader" --smoke-test
echo 'Tests and build passed. Launch with ./run-linux.sh'
