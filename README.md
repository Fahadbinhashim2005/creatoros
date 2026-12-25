# CreatorOS

A private content studio for short-form video creators, built with React, TypeScript and FastAPI. Draft scripts, estimate reading time and inspect local video files.

![CreatorOS dashboard with sample channel performance](docs/desktop.png)

For phone and laptop access with the laptop off, see [personal cloud setup](docs/CLOUD.md). Use **Set up CreatorOS Cloud.cmd** for Vercel and Neon. The local instructions below open a separate laptop-only workspace.

The private app stores drafts in SQLite on this laptop. The signed-in local workspace supports read-only YouTube and Instagram accounts, cached analytics and scheduled publishing rehearsals. Follow the [social setup and verification guide](docs/social-integration-status.md) to configure provider access. Preview and cloud still use samples. Publishing, payments and paid AI remain disabled.

## Start here

1. Double-click **Start CreatorOS.cmd** in this folder. The first run asks for an email and a password of 12–256 characters in the console. Input is hidden for the password. The email is a local username. No email is sent.
2. Keep the console open. Sign in at [localhost](http://localhost:8090/login) in Chrome or Edge. Use the exact hostname. The app listens only on this laptop.
3. Select **New draft**, choose a channel and write your script. The reading estimate assumes 145 words per minute. Export text saves a separate copy in your browser's download location. Choose **Save draft** to keep it in CreatorOS. Reopen from **Content Studio**. Edits replace the current draft with a version check. There is no revision browser yet.
4. In **Content Studio**, choose a local MP4 or WebM to check playback, resolution, aspect ratio and duration. The video stays in the browser. Navigating away releases it. The app does not attach it to a draft or approve it for publication.
5. Sign out from the account menu and press Ctrl+C in the console to stop. Closing the browser alone leaves the local process running. Active sessions expire after 12 hours.

For a disposable tour, double-click **Preview CreatorOS.cmd** and open [the preview](http://127.0.0.1:4173/demo). The preview blocks all API access and stores edits only in memory. Reloading discards them. Both launchers can run at once. To save work, use the private app. Ctrl+K searches the workspace.

## Local data and limitations

- The database is `local/creatoros-demo.db` even for private drafts. The name reflects demo integrations. The file contains draft text, account information and password hashes. It is not an encrypted vault. Restrict access to your Windows account. With the app stopped, keep a protected backup of the whole local folder before changing machines or updating the schema. Protect any exported scripts separately.
- Do not delete the database to reset a password. There is no email recovery service. To revoke every session run `..\..\.venv\Scripts\python.exe manage.py revoke` from apps/api while the app is closed.
- By default the local app uses HTTP on loopback for Chrome/Edge, with Secure, HttpOnly, SameSite=Strict cookies. The launcher supports a trusted localhost certificate for HTTPS. Instagram requires HTTPS here. Do not proxy the app to a network. If a port is busy, verify the running app before entering credentials.
- The manifest and service worker provide a desktop installation path where supported and an offline message. An installed shortcut still requires the local process. Actual desktop installation has not been verified. Phone access is deferred.
- The launcher ignores inherited DATABASE_URL and starts the local sync worker. .env.example documents the process configuration. The app does not load .env files automatically. Provider credentials are optional for drafting and required to link accounts. Publishing flags fail closed.

## Rebuild on Windows

The current laptop already has the virtual environment, dependencies and built app. Rebuild if moving the source or making changes. Use Python 3.11 and Node 24. Start PowerShell at the repository root.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r apps/api/requirements.txt
npm.cmd ci --prefix apps/control-center
npm.cmd run build --prefix apps/control-center
& '.\Start CreatorOS.cmd'
```

The launcher runs Alembic to head and calls the owner CLI only if needed. For a manual start use a fresh PowerShell process with no database URL set.

```powershell
Set-Location apps/api
..\..\.venv\Scripts\python.exe manage.py setup
..\..\.venv\Scripts\python.exe -m uvicorn main:app --host 127.0.0.1 --port 8090 --no-proxy-headers --no-access-log
```

## Verification

Run from the repository root with the private app stopped. Chrome and FFmpeg are required for the browser suite. Tests use disposable credentials and databases.

```powershell
.\.venv\Scripts\ruff.exe check apps/api tests
.\.venv\Scripts\python.exe -m pytest apps/api -q
npm.cmd run lint --prefix apps/control-center
npm.cmd run build --prefix apps/control-center
npm.cmd test --prefix apps/control-center
.\.venv\Scripts\python.exe tests/integration/restart.py
```

An additional optional Windows compatibility test uses an ephemeral PostgreSQL cluster on loopback. It does not touch any existing database or run as a service.

```powershell
npm.cmd install --prefix .cache/pg --ignore-scripts --no-audit --no-fund '@embedded-postgres/windows-x64@17.12.0-beta.19'
.\.venv\Scripts\python.exe tests/integration/local_postgres.py
```

See [decisions](docs/decisions/0001-foundation.md), [progress](docs/PROGRESS.md), [roadmap](docs/PLAN.md), [desktop](docs/desktop.png) and [narrow screen](docs/mobile.png). The blueprint is an unchanged reference copy. The current scope is local Windows only.

## Local SQLite backups and recovery

The Windows launcher uses `local/creatoros-demo.db`. While the app runs, its worker checks at startup and every 15 minutes for today's local backup. It keeps the latest 14 daily copies in `local/backups`. Manual copies are retained separately. Backups use the SQLite online backup API and pass integrity and foreign key checks before rotation. Check the backup directory after startup and the launcher output for failures.

Run the following from the project root in PowerShell to create a manual snapshot and restore it into a fresh directory for inspection.

```powershell
$snapshot = .\.venv\Scripts\python.exe apps/api/snapshots.py backup
if ($LASTEXITCODE -eq 0) {
    .\.venv\Scripts\python.exe apps/api/snapshots.py restore $snapshot local/recovery-check
}
```

For historical recovery, supply the chosen backup path in place of `$snapshot`. Use a new directory each time. Restore creates `recovered.db`, clears sessions and pending OAuth requests, and checks the result. It leaves the live file untouched and runs no social worker. Inspect the recovered data offline. To switch, stop CreatorOS, preserve the current database and any matching SQLite journal, WAL and SHM files together in a separate folder, then copy the verified recovered file to `local/creatoros-demo.db`. Restart and sign in again. Connected accounts resume syncing when the worker starts.

Keep backups private. They contain drafts, password hashes, analytics and encrypted provider credentials. Preserve the original token encryption key separately in a password manager. Database snapshots exclude the environment file and video files. Copy backups to secure independent storage for protection against laptop failure.

