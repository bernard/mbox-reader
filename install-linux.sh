#!/bin/sh
set -eu
cd "$(dirname "$0")"
if [ "$(uname -s)" != Linux ] || [ "$(id -u)" = 0 ]; then
    echo 'Run as your regular Linux user without sudo.' >&2
    exit 1
fi
apps="$HOME/Applications"
data="${XDG_DATA_HOME:-$HOME/.local/share}"
launcher="$data/applications/mbox-reader.desktop"
icon="$data/icons/hicolor/1024x1024/apps/mbox-reader.png"
target="$apps/MboxReader.AppImage"
case "${1:-}" in
    --uninstall)
        rm -f "$target" "$launcher" "$icon"
        echo 'Removed Mbox Reader. Your archives, index and tags are unchanged.'
        exit 0 ;;
    '') sh build-appimage.sh; source_file="dist/MboxReader-$(uname -m).AppImage" ;;
    --prebuilt) source_file="dist/MboxReader-$(uname -m).AppImage" ;;
    *) echo 'Usage: sh install-linux.sh [--prebuilt|--uninstall]' >&2; exit 1 ;;
esac
mkdir -p "$apps" "$(dirname "$launcher")" "$(dirname "$icon")"
tmp=$(mktemp -d "$apps/.mbox-install.XXXXXXXX")
trap 'rm -rf "$tmp"' EXIT
install -m 755 "$source_file" "$tmp/MboxReader.AppImage"
QT_QPA_PLATFORM=offscreen APPIMAGE_EXTRACT_AND_RUN=1 "$tmp/MboxReader.AppImage" --smoke-test
# The launcher uses extraction so it also works without a FUSE mount.
exec_path=$(printf '%s' "$target" | sed 's/[%]/%%/g; s/["$`]/\\\\&/g')
while IFS= read -r entry; do
    case "$entry" in
        Exec=*) printf 'Exec=env APPIMAGE_EXTRACT_AND_RUN=1 "%s"\n' "$exec_path" ;;
        *) printf '%s\n' "$entry" ;;
    esac
done < linux/mbox-reader.desktop > "$tmp/launcher"
mv -f "$tmp/MboxReader.AppImage" "$target"
install -m 644 assets/mbox.png "$icon"
install -m 644 "$tmp/launcher" "$launcher"
echo "Installed $target"
echo 'Open Mbox Reader from the application menu.'
