"""Exercise the distributed Python in a throwaway profile, without host tools.

Run with the packaged interpreter using -I -B and give the packaged
python-app directory. No user database, login keychain, or provider is used.
"""
import argparse
from contextlib import closing
import io
import json
import os
from pathlib import Path
import sqlite3
import sys
import tempfile


def check_features(profile):
    from alembic import command
    from mathtutor.infrastructure.migrate import alembic_config, upgrade_db, MIGRATION_HEAD
    from pypdf import PdfReader, PdfWriter
    from sqlcipher3 import dbapi2 as sqlcipher

    db = profile / "升级测试.db"
    command.upgrade(alembic_config(str(db)), "024")
    with closing(sqlite3.connect(db)) as source:
        assert source.execute("SELECT version_num FROM alembic_version").fetchall() == [("024",)]
        source.execute("CREATE TABLE smoke_fixture (x integer)")
        source.execute("INSERT INTO smoke_fixture VALUES (572)")
        source.commit()
    upgrade_db(str(db))
    with closing(sqlite3.connect(db)) as con:
        assert con.execute("SELECT version_num FROM alembic_version").fetchall() == [(MIGRATION_HEAD,)]
        assert con.execute("SELECT x FROM smoke_fixture").fetchone() == (572,)
        assert con.execute("PRAGMA integrity_check").fetchone() == ("ok",)
        assert list((profile / "backups").glob("*.sqlite3"))

    encrypted = profile / "encrypted.db"
    with closing(sqlcipher.connect(str(encrypted))) as con:
        con.execute("PRAGMA key = 'local-disposable-smoke-test'")
        version = con.execute("PRAGMA cipher_version").fetchone()[0]
        con.execute("CREATE TABLE t (x integer)")
        con.execute("INSERT INTO t VALUES (2)")
        con.commit()
    assert not encrypted.read_bytes().startswith(b"SQLite format")
    with closing(sqlcipher.connect(str(encrypted))) as con:
        con.execute("PRAGMA key = 'local-disposable-smoke-test'")
        assert con.execute("SELECT x FROM t").fetchone() == (2,)

    data = io.BytesIO()
    pdf = PdfWriter()
    pdf.add_blank_page(width=612, height=792)
    pdf.write(data)
    assert len(PdfReader(data).pages) == 1
    return dict(migration_start="024", migration_end=MIGRATION_HEAD, pre_upgrade_backup=True,
                preserved_sentinel=True, cipher_reopen=version, pdf_roundtrip_pages=1)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("python_app", type=Path)
    args = parser.parse_args()
    app = args.python_app.resolve(strict=True)
    if not sys.flags.isolated or not sys.dont_write_bytecode or not __debug__:
        parser.error("Use the packaged Python with -I -B and assertions enabled")
    if app.name != "python-app" or app.parent != Path(sys.prefix).resolve().parent:
        parser.error("Use the packaged python-app next to the running python-runtime")
    sys.path.insert(0, str(app))
    with tempfile.TemporaryDirectory(prefix="mt-runtime-") as directory:
        for key in ("HOME", "USERPROFILE", "APPDATA", "LOCALAPPDATA", "MATHTUTOR_DATA_ROOT"):
            os.environ[key] = directory
        os.environ["PATH"] = str(Path(directory) / "no-host-tools")
        for key in tuple(os.environ):
            if key.startswith("MATHTUTOR_") and key != "MATHTUTOR_DATA_ROOT":
                del os.environ[key]
        print(json.dumps(check_features(Path(directory))))


if __name__ == "__main__":
    main()
