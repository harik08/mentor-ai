"""Read-only SQLite backup; optional offline bundle includes the semantic index and encoder."""
import argparse
from contextlib import closing
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sqlite3
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]


def backup_database(db_path=None, backup_dir=None):
    source = Path(db_path or ROOT / 'app/db/memories.db').resolve()
    if not source.is_file():
        raise FileNotFoundError('The source database does not exist; no empty backup was created.')
    destination = Path(backup_dir or ROOT / 'app/db/backups').resolve()
    destination.mkdir(parents=True, exist_ok=True)
    target = destination / ('memories_' + datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S_%f') + '.db')
    with closing(sqlite3.connect(source.as_uri() + '?mode=ro', uri=True)) as src, closing(sqlite3.connect(target)) as dst:
        src.backup(dst)
        assert dst.execute('PRAGMA integrity_check').fetchone()[0] == 'ok'
    return str(target)


def backup_bundle(project, backup_dir):
    # ponytail: Chroma's binary files need a stopped app; online multi-store snapshots need separate coordination.
    project, destination = Path(project).resolve(), Path(backup_dir).resolve()
    destination.mkdir(parents=True, exist_ok=True)
    target = destination / ('mentor_data_' + datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S_%f') + '.zip')
    with tempfile.TemporaryDirectory(prefix='mentor-backup-') as directory:
        database = Path(backup_database(project / 'app/db/memories.db', directory))
        files = [('app/db/memories.db', database)]
        for folder in ('app/db/chroma', 'app/models/all-MiniLM-L6-v2'):
            files.extend((path.relative_to(project).as_posix(), path) for path in (project / folder).rglob('*') if path.is_file())
        manifest = {name: hashlib.sha256(path.read_bytes()).hexdigest() for name,path in files}
        with zipfile.ZipFile(target, 'x', compression=zipfile.ZIP_DEFLATED) as archive:
            for name,path in files:
                archive.write(path,name)
            archive.writestr('manifest.json',json.dumps(manifest,indent=2))
    return str(target)


def restore_bundle(archive_path, destination):
    destination = Path(destination).resolve()
    if destination.exists():
        raise FileExistsError('Restore into a new folder; existing data will not be overwritten.')
    with zipfile.ZipFile(archive_path) as archive:
        manifest = json.loads(archive.read('manifest.json'))
        if set(archive.namelist()) != set(manifest) | {'manifest.json'}:
            raise ValueError('Unexpected or duplicate backup entries.')
        if len(archive.namelist()) != len(manifest) + 1:
            raise ValueError('Duplicate backup entries.')
        # Verify every member before creating the destination.
        for name,expected in manifest.items():
            path = (destination / name).resolve()
            if not path.is_relative_to(destination) or not name.startswith(('app/db/', 'app/models/')) or ':' in name or '\\' in name:
                raise ValueError('Unsafe backup path.')
            if hashlib.sha256(archive.read(name)).hexdigest() != expected:
                raise ValueError('Backup checksum failed.')
        destination.mkdir(parents=True)
        for name in manifest:
            path = destination / name
            path.parent.mkdir(parents=True,exist_ok=True)
            path.write_bytes(archive.read(name))
    with closing(sqlite3.connect((destination / 'app/db/memories.db').as_uri() + '?mode=ro',uri=True)) as conn:
        assert conn.execute('PRAGMA integrity_check').fetchone()[0] == 'ok'
    return str(destination)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--full', action='store_true', help='App MUST be stopped; include Chroma and saved encoder, exclude secrets')
    parser.add_argument('--output', default=str(ROOT / '.private/backups'))
    parser.add_argument('--restore', help='Archive to restore into --output, which must not already exist')
    args = parser.parse_args()
    result = restore_bundle(args.restore,args.output) if args.restore else backup_bundle(ROOT,args.output) if args.full else backup_database(backup_dir=args.output)
    print('Saved: ' + result)
