# Project facts and rollback

Project facts use the assistant database's existing kv table. Keys beginning
with project-fact:v1: hold one fact each. No schema migration, backfill or
conversion of personal memory is needed. Existing builds automatically send
rows from memory to the configured model. Adding scope columns there would
expose local-only project facts after downgrade. Older builds ignore these
versioned keys. Neither Second Brain nor MEMORY.md is an input.

Before an upgrade, close Igris and back up the profile including SQLite files.
For rollback, close Igris and restore the previous build with the same database.
Project facts remain dormant until re-upgrade. For permanent deletion use Forget
before downgrading. Expiry is enforced on access, so while downgraded or idle
expired bytes may remain on disk. Deletion is logical, not secure erasure.
A future schema version must migrate in a transaction and retain older keys
until successful verification. Do not restore an old database over newer user data.
