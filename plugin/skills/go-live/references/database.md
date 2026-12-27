# The app's database

Changing the shape of a database is the one step that a new deploy can't undo. So nothing changes it without a backup that was restored and compared first. With no tested backup, the change doesn't run and the new version doesn't go live.

**In the commands on this page,** `PLUGIN_FOLDER` stands for App Goblin's own folder: the one above this page that holds `scripts` and `skills`. Put its full path there.

## Set it up once

1. Say what a database adds to the bill, with the `database` note from `cost_note.py`, and wait for their yes. Then add Railway's Postgres to the project, named `Postgres`.
2. On the app's service, set the variable `DATABASE_URL` to `${{Postgres.DATABASE_URL}}`. That's a pointer to the address and not the address itself, so nobody has to see a password.
3. Keep the files that describe each change inside the server's package, because only that folder goes into the container. Then run `prepare` again, with the command that makes the changes:

```bash
python3 "PLUGIN_FOLDER/scripts/deploy.py" prepare PATH_TO_REPO --app-name "APP NAME" --repo OWNER/REPO --server PACKAGE.MODULE:NAME --change-database "alembic -c PACKAGE/alembic.ini upgrade head"
```

4. It adds `change_database.py` to the app's `scripts` folder, and changes files that are already there. Show the person what changes, and add `--replace` after their yes.
5. Set the service's **Pre-deploy Command** to `python ./scripts/change_database.py` and then the same command. Railway runs it before each new version goes live, and keeps the old version up if it fails. `.railway/railway.ts` holds the same command, and it only counts once somebody applies that file.

Never run the command that changes the database in any other way, and never let the server run it when it starts.

## What happens at each deploy

1. The script copies the database into an empty one on the same server.
2. It compares every table by its number of rows and a checksum.
3. Only if all of them match does it run the change.

It keeps the newest seven copies, named `goblin_backup_` and the time. Each takes as much space as the database, so tell the person when that starts to matter. A copy that can't be removed is named in the log and stops nothing.

Two things can stop a backup later on:

- **A large database:** copying takes longer as it grows, and each deploy waits for it. Railway ends a pre-deploy command that takes too long, and the person can raise that limit on the service.
- **A newer Postgres:** the tools in the container have to be at least as new as the server. If the log says that the versions don't match, raise the number in both lines about Postgres in the `Dockerfile`.

After a deploy, save its pre-deploy log to a file, and keep the proof for the launch:

```bash
python3 "PLUGIN_FOLDER/scripts/deploy.py" backup PATH_TO_REPO --log FILE
```

## If the server itself is lost

The copies are on the same server, so they don't help then. Railway has backups of its own for that, on the database's **Backups** tab. Turn on the daily one if their plan has it, and tell the person which of the two they have.

## Go back to a backup

Everything that people saved since the backup is lost, so say which hours that is and wait for a yes. Then:

1. Set `DATABASE_URL` on the app's service to the same database server with the backup's name at the end:

```text
postgresql://${{Postgres.PGUSER}}:${{Postgres.PGPASSWORD}}@${{Postgres.PGHOST}}:${{Postgres.PGPORT}}/goblin_backup_20261225103000
```

2. Go back to the version from before the change, and check it with `watch`.
3. Leave the damaged database where it is until the person says that nothing is missing.
