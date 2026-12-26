from datetime import datetime, timezone
import hashlib
import shlex
import sqlite3
from email import message_from_bytes, policy
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser


class Text(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []
        self.hidden = 0

    def handle_starttag(self, tag, attrs):
        if tag in ('script', 'style', 'head'):
            self.hidden += 1
        if tag in ('p', 'br', 'div', 'tr', 'li', 'h1', 'h2'):
            self.parts.append('\n')

    def handle_endtag(self, tag):
        if tag in ('script', 'style', 'head'):
            self.hidden = max(0, self.hidden - 1)

    def handle_data(self, data):
        if not self.hidden:
            self.parts.append(data)


def parse(raw):
    msg = message_from_bytes(raw, policy=policy.default)
    body = msg.get_body(preferencelist=('plain', 'html'))
    content = ''
    if body is not None and not body.is_attachment():
        try:
            content = body.get_content()
        except (LookupError, KeyError):
            content = (body.get_payload(decode=True) or b'').decode(errors='replace')
        if body.get_content_type() == 'text/html':
            parser = Text()
            parser.feed(content)
            content = ''.join(parser.parts).strip()
    files = []

    def visit(part):
        if part is not msg and part.get_content_type() == 'message/rfc822':
            files.append((part.get_filename() or 'message.eml', part))
        elif part.is_multipart():
            for child in part.iter_parts():
                visit(child)
        elif part.get_filename() or part.is_attachment() or part.get_content_maintype() != 'text':
            files.append((part.get_filename() or f'attachment-{len(files)+1}', part))

    visit(msg)
    date = str(msg.get('Date', ''))
    try:
        date = parsedate_to_datetime(date).isoformat(' ', timespec='seconds')
    except (ValueError, TypeError, OverflowError):
        pass
    return (str(msg.get('From', '')), date, str(msg.get('Subject', '')), content), files, msg


def decoded(part):
    if part.is_multipart():
        return part.get_payload(0).as_bytes()
    value = part.get_payload(decode=True)
    if value is None:
        raise ValueError('Cannot decode this attachment')
    return value


def connect(path):
    db = sqlite3.connect(path, timeout=20)
    db.execute('pragma journal_mode=wal')
    db.create_function('fold', 1, str.casefold)
    db.executescript("""
    create table if not exists state(k text primary key,v text);
    create table if not exists tags(id text, tag text, primary key(id,tag));
    create table if not exists dates(message_id integer primary key, sent integer);
    create index if not exists by_date on dates(sent);
    create virtual table if not exists mail using fts5(sender,day,subject,body,
        digest unindexed, start unindexed, length unindexed, files unindexed);
    """)
    return db


def signature(path):
    st = path.stat()
    return f'{path}:{st.st_dev}:{st.st_ino}:{st.st_size}:{st.st_mtime_ns}'


def messages(stream):
    start = None
    chunks = []
    for line in stream:
        if line.startswith(b'From '):
            if start is not None:
                yield start, b''.join(chunks)
            start = stream.tell()
            chunks = []
        elif start is not None:
            chunks.append(line)
    if start is None:
        raise ValueError('No mbox message separators found.')
    yield start, b''.join(chunks)


def index(db, path, progress, stopped):
    # Older indexes discarded seconds, so rebuild once from the archive.
    key = 'dates-v1:' + signature(path)
    if db.execute("select v from state where k='archive'").fetchone() == (key,):
        return
    with db:
        db.execute("delete from state where k='archive'")
        db.execute('delete from mail')
        db.execute('delete from dates')
    with path.open('rb') as stream, db:
        for n, (start, raw) in enumerate(messages(stream), 1):
            if stopped():
                return
            fields, files, _ = parse(raw)
            cursor = db.execute('insert into mail values(?,?,?,?,?,?,?,?)',
                       (*fields, hashlib.sha256(raw).hexdigest(), start, len(raw), len(files)))
            try:
                date = datetime.fromisoformat(fields[1])
                if date.tzinfo is None:
                    date = date.replace(tzinfo=timezone.utc)
                sent = int(date.timestamp())
            except (ValueError, OverflowError, OSError):
                sent = None
            db.execute('insert into dates values(?,?)', (cursor.lastrowid, sent))
            if n % 200 == 0:
                db.commit()
                progress(n)
        if 'dates-v1:' + signature(path) != key:
            raise ValueError('The archive changed. Reopen it.')
        db.execute("insert into state values('archive',?)", (key,))


def search(db, terms, tag='', offset=0, has_attachments=False, oldest_first=False):
    clauses, args = [], []
    for field, value in terms.items():
        if not value.strip():
            continue
        if field == 'day':
            clauses.append('instr(day,?)')
            args.append(value.strip())
        elif field in ('sender','subject','body','all'):
            prefix = '' if field == 'all' else field + ':'
            for word in shlex.split(value, posix=False):
                word = word.strip('"')
                if word:
                    clauses.append('mail match ?')
                    args.append(prefix + '"' + word.replace('"','""') + '"')
    if has_attachments:
        clauses.append('files > 0')
    if tag:
        clauses.append('digest in (select id from tags where tag=?)')
        args.append(tag)
    where = ' and '.join(clauses) or '1'
    direction = 'asc' if oldest_first else 'desc'
    return db.execute(f"""select sender,day,subject,digest,start,length,files,
        (select group_concat(tag, ', ') from tags where id=digest)
        from dates join mail on mail.rowid=dates.message_id where {where}
        order by sent {direction} nulls last, message_id {direction} limit 101 offset ?""",
        (*args, offset)).fetchall()
