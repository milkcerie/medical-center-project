"""main"""
import argparse
import shutil
import sys
from pathlib import Path

from medcenter import backup, db


def main():
    parser = argparse.ArgumentParser(description="Medical Center Management System")
    parser.add_argument("--data-dir", help="folder for the database and attachments (default: ./data)")
    parser.add_argument("--reset-demo", action="store_true", help="delete all data and create the demo data again")
    parser.add_argument("--restore", metavar="ZIP", help="restore a backup zip (the current data is replaced)")
    args = parser.parse_args()
    if args.data_dir:
        db.DATA_DIR = Path(args.data_dir)
    if args.restore:
        db.DATA_DIR.mkdir(parents=True, exist_ok=True)
        backup.restore(args.restore, db.DATA_DIR)
        print("Backup restored into", db.DATA_DIR)
        return
    if args.reset_demo:
        shutil.rmtree(db.DATA_DIR, ignore_errors=True)
    new = not (db.DATA_DIR / "medcenter.db").exists()
    db.DATA_DIR.mkdir(parents=True, exist_ok=True)
    db.connect(db.DATA_DIR)
    if new:
        from medcenter import seed
        seed.seed()
        print("Created demo data. Log in with e.g. reception@medcenter.test / demo1234")
    try:
        from medcenter.gui.app import App
    except ImportError as e:
        sys.exit(f"Tkinter is not available ({e}). On Debian/Ubuntu: sudo apt install python3-tk")
    App().mainloop()


if __name__ == "__main__":
    main()
