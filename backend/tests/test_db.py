import tempfile
import unittest
from pathlib import Path
from rootstrike.db import Database

class DatabaseTests(unittest.TestCase):
    def test_migrations_and_settings_persist(self):
        with tempfile.TemporaryDirectory() as tmp:
            db=Database(Path(tmp)/'test.sqlite3')
            db.set_setting('llm_mode','hybrid')
            self.assertEqual(db.setting('llm_mode'),'hybrid')
            self.assertEqual(db.one('SELECT version FROM schema_migrations')['version'],1)
            db.conn.close()

if __name__=='__main__': unittest.main()
