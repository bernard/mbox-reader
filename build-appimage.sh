#!/bin/sh
set -eu
cd "$(dirname "$0")"
sh build-linux.sh
arch=$(uname -m)
case "$arch" in
    x86_64|aarch64) ;;
    *) echo "Unsupported AppImage architecture: $arch" >&2; exit 1 ;;
esac
work=$(mktemp -d "$PWD/build/appimage.XXXXXXXX")
trap 'rm -rf "$work"' EXIT
dir="$work/MboxReader.AppDir"
mkdir -p "$dir/usr/lib" "$dir/usr/bin"
cp -a "dist/Mbox Reader" "$dir/usr/lib/mbox-reader"
cp linux/AppRun linux/mbox-reader.desktop "$dir/"
chmod 755 "$dir/AppRun"
ln -s '../lib/mbox-reader/Mbox Reader' "$dir/usr/bin/mbox-reader"
cp assets/mbox.png "$dir/mbox-reader.png"
ln -s mbox-reader.png "$dir/.DirIcon"
tool=$(command -v appimagetool || true)
if [ -z "$tool" ]; then
    tool="$work/appimagetool"
    curl --fail --location --retry 3 --proto '=https' \
        "https://github.com/AppImage/appimagetool/releases/download/continuous/appimagetool-$arch.AppImage" -o "$tool"
    chmod 755 "$tool"
fi
image="MboxReader-$arch.AppImage"
ARCH="$arch" APPIMAGE_EXTRACT_AND_RUN=1 "$tool" "$dir" "$work/$image"
chmod 755 "$work/$image"
QT_QPA_PLATFORM=offscreen APPIMAGE_EXTRACT_AND_RUN=1 "$work/$image" --smoke-test
mv -f "$work/$image" "dist/$image"
echo "AppImage ready in dist/$image"
