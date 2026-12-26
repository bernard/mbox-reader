# Mbox Reader

An offline, read-only desktop viewer for uncompressed mbox archives. No mail account, browser, server, or separate Python installation is needed to use a packaged build.

## Open a backup

Extract your Google Takeout ZIP or tar archive first. Start Mbox Reader, choose the Takeout/Mail directory and then select an mbox. Use All files for extensionless archives. On subsequent launches the file picker starts in the last folder. Use **File → Open Folder** to change directories or **File → Open Archive** to choose another file.

The initial scan runs in the background. Allow disk space for a full-text index. Switching files replaces the active index. Returning to an unchanged active file reuses it. Keep the original file available to view messages and attachments. The reader expects conventional mbox separators with body lines beginning with "From " escaped.

## Find and organize messages

Choose Keywords, From, Date, Subject or Content in the dropdown, enter text and press Return or Search. Repeat with another field to narrow the results. Click a condition below the search bar to remove it, or Clear to reset everything. Keywords matches whole words across sender, date, subject and message text. Put phrases in double quotes. Enter multiple terms or combine fields to require all of them. Date accepts a year, YYYY-MM or YYYY-MM-DD using the message's own time zone. Attachment contents are excluded. Results appear 100 at a time. The Date order menu above the message list switches between Newest to oldest (default) and Oldest to newest. The choice applies to all results and persists across sessions. Sorting uses the message Date header with time zone offsets applied. Dates without offsets use UTC. Missing or unreadable dates appear last in both directions. Older search indexes rebuild once to include seconds.

Click Tag or Edit tags, enter comma-separated tags and press OK. Clear the text and save to remove them. Use the tag menu to filter. Tags follow byte-identical messages across archives.

HTML uses Qt's supported formatting. Embedded and separately attached images in supported formats display locally. Remote images, scripts and link navigation are disabled. Messages with attachments show a paperclip and a count. Check **Has attachments** to find them in the open archive, alone or alongside other filters. Inline images count as attachments.

Choose a file below the message and click **Save…** to save a decoded copy, or use **Save all…** to export everything from that message into one folder. Bulk export numbers duplicate filenames automatically. Existing files are protected. Both dialogs remember the last successful save directory across sessions, separately from the archive folder.

## Local data

The SQLite database includes unencrypted searchable message text, the last folder and tags. On macOS it lives under ~/Library/Application Support/Mbox Reader/ and on Linux under ~/.local/share/Mbox Reader/ by default. Close the app before backing up this directory. Removing it resets the index, tags and folder history.

## Build from source

Use Python 3.12 with SQLite FTS5 on the target system.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python -m unittest
sh build.sh
```

On macOS open dist/Mbox Reader.app. Local builds are ad hoc signed and lack Apple notarization. On Linux keep the entire dist/Mbox Reader directory together and run its Mbox Reader executable. A graphical desktop and standard Qt platform libraries are required. See .github/workflows/build.yml for Ubuntu dependencies and automated packaging. For development run python reader.py.

The project source is MIT licensed. Bundled Python, Qt, PySide6 and other dependencies retain their own licenses. Qt and PySide6 are dynamically linked. See [Qt licensing](https://www.qt.io/licensing/) and [Qt for Python sources](https://code.qt.io/cgit/pyside/pyside-setup.git/) for redistribution information.

## File menu and About

Open Recent lists up to ten successfully opened archives. Clear Menu removes those paths from the list. Close Archive keeps the app open. Save Message As exports the selected message with its attachments as an .eml file. Print Message opens the system print dialog. Quit Mbox Reader closes the app, including during indexing.

Use Help → About Mbox Reader for version information, credits, privacy details and the MIT license. On macOS the application menu also provides About and Quit.
