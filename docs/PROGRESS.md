# M0 local delivery record

The Windows laptop is the only runtime in scope. No remote system was contacted for deployment. The owner account is intentionally unset until first launch. The bootstrap CLI stores a password hash locally. No real accounts, publishing, spending, merchant or agent actions were enabled.

## Delivered

- [x] Source tree, reference blueprint, review, decision record, local launchers, reproducible dependency lists, installation guide and test fixtures.
- [x] FastAPI, Alembic, SQLAlchemy, revocable sessions, login throttling, origin and CSRF verification, audit activity and version-checked draft edits.
- [x] Separate disposable preview with its API blocked, mobile and desktop layouts, sample dashboard, date filters, channel toggles, mock connections, notifications, search and locked pause control.
- [x] Local text draft creation, editing, reading-time estimate, text export and browser-only video playback with basic format checks.
- [x] Manifest, local fonts, icons, network-only service worker with offline notice. No third-party font or chart CDNs.
- [ ] Actual Chrome/Edge app installation, owner-chosen credentials and backup restore on this laptop. No actual phone or private network testing.
- [ ] Immutable approval, saved media, worker, generation, publication, external metrics and commerce remain future work.

## Verification record

| Check | Result |
|---|---|
| Ruff, Biome, TypeScript, Vite, pip check, Alembic check | Passed |
| SQLite API suite | 6 passed |
| PostgreSQL 17.12 API suite on a disposable local cluster | 6 passed. Found and corrected local-offset session expiry. Cluster stopped. |
| Playwright in installed Chrome | 4 passed. Demo navigation, date range, search, owner session, save, export, reload, edit, mock disconnect, sign-out, narrow viewport, offline notice, in-browser video check. |
| Launcher restart | Passed with disposable credentials and automated browser opening replaced by a readiness signal. Both starts used the same disposable SQLite file. |
| Preview launcher | Started via Windows command file with browser auto-open suppressed. Chrome loaded the overview and created a temporary draft. The private overview API returned 401. |
| Visual checks | [1440px desktop](desktop.png), [360px viewport](mobile.png). Emulation only. |

The browser video test uses a one-second silent FFmpeg test pattern. The network was disabled before file selection. The video source was a browser blob and no write to the app was observed. An earlier unrestricted network assertion also counted browser-injected Kaspersky requests. This check covers the app, not other installed software.

The Windows PostgreSQL utility logged restricted-token warnings under the sandbox before completing initialization. Starlette flagged the test client's httpx compatibility path as deprecated. Update that test dependency before a future framework upgrade. Neither warning prevented verification.

## Changelog

Initial laptop build adds the private app and sample workspace. Draft editing, text export and browser video checks start the local studio workflow. Remote access and server deployment are deferred by owner preference. The original cross-device M0 exit gate remains untested.
