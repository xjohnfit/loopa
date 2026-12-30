# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

Loopa Pro is a daily task planner: React Native/Expo mobile app + Express/Postgres API, deployed to a self-managed K3s cluster with a GitHub Actions CI/CD pipeline and an EAS-built iOS app. It's a portfolio project meant to run as a real production system, not a demo — see `README.md` for the product pitch and `LOOPA-BUILD-GUIDE.md` for the full technical write-up (schema, every route, design system, deployment pipeline).

## Repo layout

```
backend/      Express API — auth, tasks, categories, days
mobile/       Expo / React Native app
kubernetes/   Deployment manifests (templated with envsubst, rendered per-deploy)
appstore/     App Store submission writeup (screenshots live in Google Drive; REVIEW-CREDENTIALS.local.md is gitignored)
design/       Logo master (brand/mark.svg) + transparent export; not served or bundled
.github/workflows/  CI/CD pipeline (deploy.yml)
```

`mobile/` and `backend/` are independent npm projects (no workspace/monorepo tooling) — `cd` into one before running its scripts. `mobile/CLAUDE.md` and `mobile/AGENTS.md` add one Expo-specific note: **Expo SDK 57 is newer than this model's training data** — check https://docs.expo.dev/versions/v57.0.0/ before writing Expo-specific code rather than assuming prior knowledge still applies.

## Commands

### Backend (`cd backend`)
```bash
npm run dev     # tsx watch src/index.ts — hot-reload dev server
npm run build   # tsc -> dist/
npm start        # node dist/index.js (production)
```
There is no lint or test script defined yet — CI's `npm run lint --if-present` / `npm test --if-present` steps are currently no-ops. Don't assume a test suite exists.

### Mobile (`cd mobile`)
```bash
npx expo start          # start Metro, choose platform interactively
npm run ios / android / web
```
No lint/test scripts defined here either. Typechecking is `npx tsc --noEmit` (strict mode, via `expo/tsconfig.base`).

### Local database
```bash
brew install postgresql@16 && brew services start postgresql@16
psql -U loopa_user -d loopa -f backend/db/schema.sql
```
This project documents a native Homebrew Postgres for local dev (not Dockerized), with `backend/db/schema.sql` as the source of truth for fresh installs. Copy `backend/.env.example` to `backend/.env` and fill in `DATABASE_URL` / `JWT_SECRET` before `npm run dev`.

## Architecture

### Data model (4 tables, all scoped by `user_id`)
- **`users`** — email + bcrypt password hash.
- **`categories`** — user-owned `name` + `color`. Every task must belong to one (`category_id` is `NOT NULL`, `ON DELETE CASCADE` — deleting a category deletes its tasks).
- **`tasks`** — `recurrence` is `'recurring'` (a template shown every day from `created_at` until archived) or `'once'` (pinned to a single `scheduled_date`). Deletion is soft: `is_active = false` + `archived_at`, not a row delete.
- **`task_completions`** — one row per `(task_id, date)`, upserted only when a task is actually toggled — "was this done on date X" is a real queryable fact, not derived.

The rule that makes recurring-vs-one-off work is one query, in `backend/src/routes/daysRoutes.ts`: a task shows up on a given day if it's `recurring` and was active on that date (`created_at <= date` and not yet archived, or archived on/after that date), **or** it's `once` and `scheduled_date` matches exactly. That's the only place this logic lives — a one-off task is structurally incapable of appearing (or being deletable) on any day but its own.

Schema evolution: `backend/db/schema.sql` is the fresh-install source of truth. `backend/src/lib/migrate.ts` holds additive, idempotent upgrades (`CREATE TABLE IF NOT EXISTS`, `ADD COLUMN IF NOT EXISTS`, etc.) for existing databases, and runs automatically at boot before the server starts listening (see `runMigrations()` in `backend/src/index.ts`) — there is no manual migration step or CLI. When changing the schema, update both: `schema.sql` for new installs, a new idempotent block in `migrate.ts` for existing ones.

### Backend request flow
`backend/src/index.ts` wires everything: CORS + JSON body parsing, then `/api/auth` is public while `/api/tasks`, `/api/days`, `/api/categories` sit behind `requireAuth` (`backend/src/middleware/requireAuth.ts`), which reads a `Bearer` JWT, verifies it (`backend/src/lib/auth.ts`), and sets `req.userId` (typed via `backend/src/types/express.d.ts`) for every downstream handler. Every query in every route is manually scoped by `req.userId` — there's no ORM or row-level-security layer doing this for you, so a new route/query must repeat the `WHERE user_id = $n` pattern itself. `backend/src/lib/DBConn.ts` exports the shared `pg` pool.

Tokens are 30-day JWTs (`signToken`/`verifyToken` in `lib/auth.ts`); passwords are bcrypt-hashed with cost factor 12.

### Mobile state & data flow
- **Redux Toolkit store** (`mobile/src/app/store.ts`): three slices — `api` (RTK Query, `mobile/src/api/apiSlice.ts`), `auth` (`mobile/src/features/auth/authSlice.ts`), `ui` (`mobile/src/features/ui/uiSlice.ts`).
- **`apiSlice.ts`** is the single point of contact with the backend: every endpoint, request/response type, and cache tag (`Tasks` / `Day` / `Categories`) lives there. `prepareHeaders` reads the JWT from `state.auth.token` and attaches it as `Authorization: Bearer`. `BASE_URL` is hardcoded to the production API (`https://api.loopa.codewithxjohn.com/api`) — there's no separate dev/staging API target.
- **Auth persistence**: the JWT lives in `expo-secure-store` (not `AsyncStorage`), written/read via `mobile/src/features/auth/tokenStorage.ts`. `bootstrapAuth` (dispatched once from `RootNavigator`) reads it back on launch. Sign-out clears both the token and the entire RTK Query cache so no data leaks across accounts on the same device.
- **Navigation** (`mobile/src/navigation/RootNavigator.tsx`): a single native-stack `Stack.Navigator` that swaps its whole screen set based on `auth.token` presence — signed out sees only `Auth`; signed in sees `DailyTasks`/`ManageTasks` plus `TaskForm`/`CategoryForm` as modal screens. There's no separate auth/app navigator split.
- **Grouped lists**: both the daily view and the manage-tasks list render as a `SectionList` built by `mobile/src/utils/taskGrouping.ts`, not a flat list — `groupTasksByRecurrenceAndCategory` (recurring first, then "just for today", category-grouped within each) drives the daily view; `groupTasksByCategory` (flat, since everything there is recurring) drives Manage Tasks. New task-list UI should build sections through these helpers rather than sorting/filtering ad hoc.
- **Theming**: `mobile/src/theme/` — `useTheme()` derives light/dark colors from `useColorScheme()` (system-driven, no manual toggle), plus shared `spacing`, `radii`, `typography`, and a `shadow()` helper that branches per-platform (iOS shadow props vs. Android `elevation`). UI primitives live under `mobile/src/components/ui/`; screen-specific components sit directly under `mobile/src/components/`.

### CI/CD (`.github/workflows/deploy.yml`)
Triggered on pushes to `main` touching `backend/**` or `kubernetes/**`. Pipeline: `test-backend` → `trivy-fs-scan` (filesystem/secret/misconfig scan, advisory) → `build-and-push` (multi-stage Docker build, tagged `main-<short-sha>`) → `scan-images` (Trivy on the built image, **blocking** on fixable CRITICAL CVEs) → `deploy` (gated behind a GitHub Environment requiring manual approval; renders `kubernetes/*.yml` via `envsubst`, applies them, waits on rollout, `kubectl rollout undo` automatically on failure). Mobile changes don't go through this pipeline — iOS ships via `eas build`/`eas submit` (see `mobile/eas.json`) instead.

### Deployment topology
Expo RN app → HTTPS/REST + bearer token → Express API in K3s (Traefik ingress, cert-manager/Let's Encrypt) → Neon Postgres over TLS. Kubernetes manifests in `kubernetes/` are templates (`${VAR}` placeholders) filled by CI from GitHub Environment secrets/vars at deploy time — they're not directly `kubectl apply`-able as checked in.
