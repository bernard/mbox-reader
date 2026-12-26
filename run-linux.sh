#!/bin/sh
set -eu
cd "$(dirname "$0")"
exec "./dist/Mbox Reader/Mbox Reader"
