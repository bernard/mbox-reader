# Mbox Reader for Linux

Recommended starting environment is Ubuntu 24.04 x86-64 with Python 3.12.
Extract the ZIP into a writable folder. Open a terminal there. The first
build downloads Python dependencies. The built reader runs offline.

## Ubuntu 24.04 prerequisites

```sh
sudo apt update
sudo apt install python3 python3-venv binutils curl file desktop-file-utils squashfs-tools libegl1 libgl1 libxkbcommon-x11-0 libxcb-cursor0 libxcb-icccm4 libxcb-keysyms1 libxcb-shape0 libxcb-xinerama0 libxcb-render-util0 libxcb-xkb1 libfontconfig1 libdbus-1-3
```

On other distributions install equivalent packages. Use a desktop session
with X11 or Wayland. If needed, select Python with PYTHON=python3.12.

## Install the standalone AppImage

From the extracted folder run as your normal user, without sudo:

```sh
sh install-linux.sh
```

This builds and tests the reader, packages it using appimagetool, and installs
~/Applications/MboxReader.AppImage plus a per-user application menu entry.
Open Mbox Reader from your desktop menu. No virtual environment or source
folder is needed to run it. The menu uses extract-and-run for systems without
FUSE. To run it manually without FUSE use:

```sh
APPIMAGE_EXTRACT_AND_RUN=1 "$HOME/Applications/MboxReader.AppImage"
```

Builds target the current Linux architecture (x86_64 or aarch64). The build
uses appimagetool from PATH or downloads the official continuous release from
https://github.com/AppImage/appimagetool/releases/tag/continuous and runs it.
The tool can download the AppImage runtime during packaging.

Run the installer again to update. To remove only the app, launcher and icon
run `sh install-linux.sh --uninstall` from this folder. Local data is retained.

To build without installing, use `sh build-appimage.sh`. To install an already
built matching dist/MboxReader-ARCH.AppImage use `sh install-linux.sh --prebuilt`.

## Alternative directory build and test

```sh
sh build-linux.sh
sh run-linux.sh
```

The build creates .venv, runs the tests on synthetic mail in temporary
directories, builds with PyInstaller and launches a headless startup check.
Run without sudo. Rebuilding replaces the generated app directory.
Keep the entire dist/Mbox Reader directory together when moving the app.
To repeat the tests without rebuilding, run `.venv/bin/python -m unittest -v`.

## Manual checks

1. Choose the examples folder and open sample.mbox. Expect two messages.
2. Check Has attachments. Only the receipt should remain. Save all attachments into a temporary folder and verify receipt.txt reads "Sample receipt".
3. Clear the filters and search Subject for Welcome. Tag it and reopen the archive to check the tag persists.
4. Open Help → About Mbox Reader → License. Scroll down, then click Back and Done. Check the buttons stay below the text.
5. Quit with Ctrl+Q. Launch again and check the file picker returns to the examples folder.

For a Qt startup error, run `QT_DEBUG_PLUGINS=1 sh run-linux.sh` to identify missing system libraries. The headless smoke test does not check the graphics driver or desktop integration.
