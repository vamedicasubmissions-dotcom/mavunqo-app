import os
import sqlite3
import tempfile
import unittest

from backend.db import backup_database, init_db
from backend.seed import seed_database


class TestPersistenceBackup(unittest.TestCase):
    def test_backup_database_and_integrity_check(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmpdir:
            src_db = os.path.join(tmpdir, "var_data", "mavunqo.db")
            dst_db = os.path.join(tmpdir, "backups", "mavunqo_backup.db")
            conn = init_db(src_db)
            conn.close()
            seed_database(src_db)

            out_path = backup_database(src_db, dst_db)
            self.assertTrue(os.path.isfile(out_path))

            bconn = sqlite3.connect(out_path)
            try:
                integrity = bconn.execute("PRAGMA integrity_check;").fetchone()[0]
                self.assertEqual(integrity, "ok")
                count = bconn.execute("SELECT COUNT(*) FROM businesses WHERE status = 'approved'").fetchone()[0]
                self.assertEqual(count, 3)
            finally:
                bconn.close()


if __name__ == "__main__":
    unittest.main()
