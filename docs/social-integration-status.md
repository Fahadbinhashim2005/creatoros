# Social integrations on Windows

**Ready for local configuration.** No owner account has been authorized or checked against YouTube Studio or Instagram Insights. All provider calls in the tests used fixtures. No upload, payment, developer account creation or deployment took place.

One admin can create multiple workspaces. Existing data appears in Main workspace. Choose New workspace, enter a channel name, then use Connect YouTube and select the Google account managing that channel. Each workspace accepts one YouTube channel and one Instagram professional account. Each tab selects its own workspace. The same channel can only be linked once. Preview and cloud retain sample controls. Reconnect requires the same provider ID. To switch identities, disconnect first. Disconnect removes the local grant, media, snapshots, runs and associated rehearsal jobs. Review decisions and the owner audit trail remain. Google revocation is attempted when the last YouTube channel is removed. Earlier disconnects keep the Google grant to protect other channels. If revocation fails, or for Instagram, remove the app in the provider's connected-app settings as well.

## 1. Prepare the project

Close the private app. Back up the protected local folder before applying migration `b721ac3d8121`. Run commands from the repository root in Windows PowerShell. This checkout already has the updated virtual environment and built frontend. To rebuild on another machine, use Python 3.11 and Node 24.

```powershell
# Only create the environment if missing
if (!(Test-Path .\.venv\Scripts\python.exe)) { python -m venv .venv }
.\.venv\Scripts\python.exe -m pip install -r apps/api/requirements.txt
npm.cmd ci --prefix apps/control-center
npm.cmd run build --prefix apps/control-center
```

The launcher automatically migrates the local SQLite database and starts the worker. You can open the workspace without provider credentials to see the setup cards. Use the same PowerShell session for configuration and launch. The process reads environment variables directly. The private launcher also reads TOKEN_ENCRYPTION_KEY and the three GOOGLE_ settings from apps/api/.env. Existing process values take priority. Keep credentials out of chat, VITE variables, shell history, screenshots and source control.

## 2. Prepare a persistent token key

Use a dedicated private PowerShell window. This example stores the Fernet key as a Windows user-protected SecureString outside the repository. It will require the same Windows account and computer to reopen. For a workspace with an existing key, use that key from your secret store instead of creating another. Keep a separate protected recovery copy. Losing the key requires reauthorization.

```powershell
$keyFile = Join-Path $env:LOCALAPPDATA 'CreatorOS-social-key.xml'
if (!(Test-Path -LiteralPath $keyFile)) {
    $newKey = .\.venv\Scripts\python.exe -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
    ConvertTo-SecureString $newKey -AsPlainText -Force | Export-Clixml -LiteralPath $keyFile -NoClobber
    Remove-Variable newKey
}
function Read-CreatorSecret([string]$Prompt) {
    $value = Read-Host $Prompt -AsSecureString
    return [System.Net.NetworkCredential]::new('', $value).Password
}
$env:TOKEN_ENCRYPTION_KEY = [System.Net.NetworkCredential]::new('', (Import-Clixml -LiteralPath $keyFile)).Password
```

For rotation set `TOKEN_ENCRYPTION_KEY` to a comma-separated list with the new key first and the previous key second. Restart the API and worker together. Each successful sync writes tokens under the first key. Wait for every account to sync or reconnect, let pending consent expire, then retain only the new key in the secret store and restart. Only tokens and PKCE verifiers are encrypted by this module. Protect the SQLite file, metadata, backups and local Windows session.

## 3. Connect YouTube first

1. In [Google Cloud](https://console.cloud.google.com/) choose a project. Enable YouTube Data API v3 and YouTube Analytics API. Configure the Google Auth Platform branding, audience and test users. Add the Google account managing the intended channel as a tester.
2. Request only `https://www.googleapis.com/auth/youtube.readonly` and `https://www.googleapis.com/auth/yt-analytics.readonly`. Create an OAuth **Web application** client and add the exact redirect `http://localhost:8090/api/v1/social/youtube/callback`. For combined HTTPS use, also register `https://localhost:8090/api/v1/social/youtube/callback`. No trailing slash. Do not use a service account.
3. In the window from step 2 run the following. Use the client ID and secret from that web client.

```powershell
$env:GOOGLE_CLIENT_ID = Read-Host 'Google web client ID'
$env:GOOGLE_CLIENT_SECRET = Read-CreatorSecret 'Google web client secret'
$env:GOOGLE_REDIRECT_URI = 'http://localhost:8090/api/v1/social/youtube/callback'
& '.\Start CreatorOS.cmd'
```

4. Sign in at [localhost](http://localhost:8090/login). Open Social Accounts, select Connect YouTube, choose the channel and grant read access. Complete the return in the same browser within ten minutes. Check the displayed ID in addition to the name. Under System, check for a completed sync. The worker checks the local queue every 30 seconds.
5. Compare public video count, subscribers, latest titles, publication state and equivalent reporting dates against Studio. A hidden count displays as unavailable. Analytics may omit recent days. Public Shorts views, engaged views and YPP qualification are different measures.

The [Google web flow](https://developers.google.com/identity/protocols/oauth2/web-server) requests offline access with S256 PKCE. External projects in Testing generally issue [seven-day refresh tokens](https://developers.google.com/identity/protocols/oauth2#expiration) for these scopes. Reconnect after expiry or revocation. Verification may be required before expanding access. This build requests neither uploads nor monetary access. A future publishing release needs separate scope consent, review of [upload restrictions](https://developers.google.com/youtube/v3/docs/videos/insert) and any applicable project audit.

## 4. Add Instagram Login

Use [Instagram Login](https://developers.facebook.com/documentation/instagram-platform/instagram-api-with-instagram-login/business-login) for Business or Creator accounts. This route uses Instagram user grants and graph.instagram.com v27.0. A Facebook Page flow and Facebook access tokens are outside this integration.

1. Configure a Meta developer app with Instagram API setup using Instagram Login. Add the professional account as an app role or tester and accept its invitation. Enable `instagram_business_basic` and `instagram_business_manage_insights`. Use the Instagram app ID and secret shown for this login product. Development access is limited to eligible roles. Confirm access level, review and business verification requirements with Meta before expanding access.
2. Register `https://localhost:8090/api/v1/social/instagram/callback` exactly. Confirm the dashboard accepts it. The laptop needs a trusted certificate valid for localhost and its matching private key in PEM format. **If Meta rejects localhost, stop here.** A provider-approved HTTPS return path still needs to be arranged. The app intentionally rejects external origins. Never expose the workspace or bypass certificate validation.
3. Stop the HTTP launcher with Ctrl+C. Keep the variables from earlier steps. Supply absolute paths and update the Google callback to the HTTPS URI registered above when using both platforms.

```powershell
$env:LOCAL_TLS_CERT = Read-Host 'Absolute localhost certificate path'
$env:LOCAL_TLS_KEY = Read-Host 'Absolute localhost private key path'
$env:GOOGLE_REDIRECT_URI = 'https://localhost:8090/api/v1/social/youtube/callback'
$env:META_APP_ID = Read-Host 'Instagram app ID'
$env:META_APP_SECRET = Read-CreatorSecret 'Instagram app secret'
$env:META_REDIRECT_URI = 'https://localhost:8090/api/v1/social/instagram/callback'
& '.\Start CreatorOS.cmd'
```

4. Sign in at [HTTPS localhost](https://localhost:8090/login). Connect Instagram and verify the professional ID, username, media and reported metrics. Test returning after a restart. Use the same variables and key each time. Close the dedicated PowerShell window when finished.

**Instagram access is short-lived.** The [documented long-lived exchange and refresh](https://developers.facebook.com/documentation/instagram-platform/instagram-api-with-instagram-login/business-login) place secrets or tokens in GET query strings. CreatorOS uses the initial grant with bearer headers and asks you to reconnect at expiry. It assumes one hour if the response omits expiry. Unattended long-term Instagram syncing remains pending a verified flow that keeps credentials out of URLs. The [profile fields](https://developers.facebook.com/documentation/instagram-platform/instagram-api-with-instagram-login/get-started), [insight permissions and metrics](https://developers.facebook.com/documentation/instagram-platform/insights) need live verification with the owner's app. Some insights depend on account size, type or media format.

## Manual launch and troubleshooting

The React build is served by FastAPI from the same origin. No separate frontend server or public API key is needed. The launcher ignores inherited DATABASE_URL. For a manual HTTP launch use a clean PowerShell window configured as above, with the app stopped. Remove any inherited test database override before starting.

```powershell
Remove-Item Env:DATABASE_URL -ErrorAction SilentlyContinue
$env:PRIVATE_BASE_URL = 'http://localhost:8090'
Set-Location apps/api
..\..\.venv\Scripts\python.exe manage.py migrate
..\..\.venv\Scripts\python.exe manage.py setup
..\..\.venv\Scripts\python.exe -m uvicorn main:app --host 127.0.0.1 --port 8090 --no-proxy-headers --no-access-log
```

For manual startup only, repeat the environment setup in a second terminal at the repository root and run the worker. Use the exact same origin, database and secrets. Append `--once` for a single pass.

```powershell
Remove-Item Env:DATABASE_URL -ErrorAction SilentlyContinue
$env:PRIVATE_BASE_URL = 'http://localhost:8090'
.\.venv\Scripts\python.exe apps/api/social_worker.py
```

- Keep the browser on localhost. The server binds 127.0.0.1 and rejects a different Host or Origin. Preview on port 4173 has no private API. The callback landing page clears the query and uses the signed-in session and CSRF token for the single-use exchange. Keep access logging off. Reconnect after changing browsers, session, port or scheme.
- Setup required means a client, callback, HTTPS prerequisite or valid key is missing. An encryption error after restart usually means the key has changed. Restore the original first. To change providers' identities disconnect before reconnecting.
- Sync requires an awake laptop and a running worker. Metadata runs every 30 or 60 minutes, detailed checks every 12 hours or on manual refresh. A two-minute cooldown and provider backoff apply. The worker claims one account at a time, reclaims interrupted runs after 15 minutes and retries transient failures up to four times. Check System for partial results and retry timing.
- The [YouTube channel](https://developers.google.com/youtube/v3/docs/channels/list) uploads playlist and video details are paged. Each sync refreshes the newest page and advances one older page. [Channel reports](https://developers.google.com/youtube/analytics/channel_reports) use Pacific reporting dates. Instagram checks detailed insights for up to ten recent media items. Seven- and 30-day Instagram totals use UTC bounds. The 90-day view requires three complete, disjoint 30-day windows. Reach stays separate. Repeated observations are never added together. Missing metrics display a dash. UI timestamps use Asia/Kolkata.
- Approvals bind a saved script revision, disclosure, rights and fact checks to selected account IDs. Reject with notes or schedule a future dry run in IST. Changes cancel pending rehearsals. Local video preview stays in the browser. No upload adapter is active. Keep PUBLISHING_PAUSED=true and SOCIAL_PUBLISH_ENABLED=false. Real uploads, live posting, ad revenue, trends and storefronts remain separate work after live account validation.

## Implementation and verification

The initial audit found owner sessions with strict cookies and CSRF checks, sample toggles, FastAPI, SQLAlchemy, Alembic and React Query. The baseline passed eight SQLite tests with one PostgreSQL-only skip, four Chrome tests, lint, build and restart checks.

- API changes live in `apps/api/social*.py`, `main.py`, `launch.py`, requirements and Alembic environment. Revision `89dc4957f116` adds consent, connections, media, snapshots, runs, reviews and jobs. Upgrade, schema check, rollback to `a95f130a8c96` and re-upgrade passed on scratch SQLite. Downgrading deletes the added tables. No owner database was migrated during development.
- Control Center changes live in `src/Social.tsx`, `src/social.css` and `src/main.tsx`. Automated browser screenshots now go to ignored test-results. Tests cover a simulated cross-site return, recovery, keyboard use, narrow layout, missing data and disconnect. No physical Android test was performed.
- Final results were 15 SQLite tests passed with one PostgreSQL-only skip, 16 PostgreSQL tests passed and five Chrome tests passed. Both linters, production build, restart, temporary HTTPS callback and isolated cloud bundle checks passed. FastAPI TestClient emitted an existing httpx deprecation warning. Provider responses and credentials were synthetic. No live provider quota, token or publishing claims have been validated.

Run from the repository root with the private app stopped. The PostgreSQL suite uses the existing temporary server binary described in the [main README](../README.md).

```powershell
.\.venv\Scripts\ruff.exe check apps/api tests
.\.venv\Scripts\python.exe -m pytest apps/api -q
npm.cmd run lint --prefix apps/control-center
npm.cmd run build --prefix apps/control-center
npm.cmd test --prefix apps/control-center
.\.venv\Scripts\python.exe tests/integration/local_postgres.py
.\.venv\Scripts\python.exe tests/integration/restart.py
.\.venv\Scripts\python.exe tests/integration/social_https.py
.\.venv\Scripts\python.exe tests/integration/cloud_bundle.py
```
