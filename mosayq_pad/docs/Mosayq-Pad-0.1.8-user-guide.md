# Backup reliability — 0.1.8

Upgrade by extracting the new source into a separate application directory and running main.py as before. Continue using your existing data directory. There is no database migration from 0.1.7 and no need to delete data or change the backup destination.

Open Backup Manager. **Apply policy** runs a background check immediately, and retries an existing warning for the same destination. For an enabled healthy policy a valid point that is not due does not produce an unnecessary additional copy. With automatic backups Off, Apply checks directory read access only; use **Backup Now** to create a manual full recovery point without automatic retention.

A previous warning remains visible during a retry. “Verified backup created” means recovery content was independently checked; if a durability or retention warning is also shown, it remains unresolved until the relevant operation succeeds. “Backup failed” means the current operation did not complete successfully. Previously verified copies are not deleted merely because a new attempt failed.

If the error recurs, read the Backup Manager status or hover over Needs attention. It now reports whether the mismatch occurred during staging or published recovery verification, and names the missing/unexpected files. Invalid catalogue rows also provide a reason in the Integrity tooltip. Do not delete backup contents or the data folder to suppress the warning. Keep earlier recovery points until a new one has been confirmed and tested (Recover to New Folder).

AppMenu, system appearance, note colours and all normal editing workflows are unchanged.
