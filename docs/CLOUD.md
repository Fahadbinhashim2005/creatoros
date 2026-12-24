# CreatorOS personal cloud setup

This setup targets a personal, non-commercial test on [Vercel Hobby](https://vercel.com/pricing) and [Neon Free](https://neon.com/pricing). It checks the account plans before creating resources. It cannot guarantee future provider terms or availability. Do not enter billing details or accept a paid trial. Revisit hosting before using the app for a business, including managing monetized content.

## On this laptop

1. Double-click **Set up CreatorOS Cloud.cmd** in the project folder. Keep the console open. Use fresh browser links from the console if earlier login codes have expired.
2. Authorize the official Vercel CLI with your personal Hobby account, then the official Neon CLI on the same Windows laptop. Choose a Free organization. If you have several eligible accounts, choose the intended one by number. Sign in directly with each service. There is no need to share codes, keys or database URLs.
3. When prompted in the console, choose your **CreatorOS cloud login**. Use a unique password of 12–256 characters and save it in your password manager. No public signup or email recovery is available. This login is independent of the local account and of both providers.
4. Wait until the script reports the login page and anonymous API check succeeded. Copy the HTTPS link shown. A successful build alone does not establish a working cloud service. A setup error is safe to report by step and error name. Keep credentials, full terminal output and browser sign-in links private.
5. Open the same link in Chrome on the laptop and phone. Sign in separately on each. Save a test draft on one device, refresh Content Studio on the other and check the text. Switch the phone to mobile data, shut down the laptop and reopen the draft. Add a home-screen shortcut from Chrome if desired.

The login page is reachable from the internet. Drafts and account details require an owner session. This is application-level access control. Keep the link private. No Tailscale, GitHub repository, domain purchase or older server is required.

## Data and limits

The app uses a new dedicated cloud database in Singapore. No local SQLite data, saved passwords, exports, blueprints, uploaded videos, screenshots or CLI credentials are included in the deployment bundle. Local and cloud workspaces are separate. To move a local draft, export its text locally and paste it into a new cloud draft. Selected videos are read on the device only.

Use the cloud URL on both devices. Refresh after changing devices. Continuous background polling is disabled in cloud mode to limit usage. An idle database can take a moment to wake. The app has no permanent scheduler, actual analytics, publishing, cloud rendering, paid AI or payment service. Only the sample reporting and current draft features are included. Keep your own script exports.

## How setup works

- The CLI tools are project-local. Their login state is under the ignored .cache/vercel-config and .cache/neon-config folders. Protect those directories as secrets. Keep local/cloud-project.json to resume with the same project IDs. Never upload the whole working directory.
- The script selects a new unique name, creates a Vercel FastAPI project and a Neon PostgreSQL 17 project, applies Alembic migrations through a direct TLS connection and grants limited privileges to a runtime role. Vercel receives only the runtime role's pooled DATABASE_URL through stdin as a production secret. It never needs the Neon admin password as an environment variable.
- Deployments use the Vercel project production hostname, HTTPS, origin checks, secure cookies, a shared login rate limit and an owner-only API. The cloud build packages only the runtime Python modules, pinned runtime requirements, deployment configuration and built UI. An alternate hostname or preview environment is rejected intentionally.
- Re-run the setup launcher to deploy updates to the same projects. Do not remove the state file to fix an issue. If creation was interrupted, check the dashboards for existing resources before retrying. If the deployment failed, inspect the Vercel build log. If provisioning stops on the database step, verify the laptop network permits outbound PostgreSQL on port 5432.
- The free-plan checks refuse a paid Vercel team or paid Neon organization. No automatic plan upgrade is implemented. Review quotas in each dashboard.

## Developer verification

The prepared laptop includes the project dependencies. On a replacement machine follow the README dependency setup first, then install the provider CLIs locally.

```powershell
npm.cmd install --prefix .cache/cloud --save-exact --no-audit --no-fund --ignore-scripts vercel@69.10.0 neonctl@9.23.0
.\.venv\Scripts\python.exe tests/integration/cloud_bundle.py
.\.venv\Scripts\python.exe tests/integration/local_postgres.py
```

These local tests simulate production configuration and validate database permissions against a disposable cluster. They do not create cloud resources or verify provider sign-ins.
