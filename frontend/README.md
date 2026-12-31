# AutoInspect AI — Frontend

Frontend for **AutoInspect AI**, a graduation research project on AI-assisted assessment of
visible exterior vehicle damage from photographs (vehicle-part segmentation, damage
segmentation, damage-to-part association, severity, repair-cost estimation, structured report).

> **Status (Step 3): research prototype connected to the local FastAPI backend.** Accounts,
> sign-in, vehicles, inspections and private photo uploads are real and persisted. **No AI model
> is connected:** the site never shows a detection, confidence score, severity category, repair
> cost or evaluation metric unless one comes from a real, trained model, and none exists yet.
> Planning documents live in [`../docs`](../docs).

## Stack

Next.js 16 (App Router, Turbopack) · React 19 · TypeScript (strict) · Tailwind CSS 4 ·
shadcn/ui-style components on Radix primitives · Lucide icons · Motion for React ·
React Hook Form + Zod · ESLint 10 (flat config) · Prettier.

## Getting started

Requires Node.js 20.9+ and npm.

```powershell
cd frontend
npm install
npm run dev
```

Start the backend first (see [`../backend/README.md`](../backend/README.md)), then open
<http://localhost:3000/register>. Use `localhost` (or `127.0.0.1`) consistently for both servers:
session cookies are SameSite.

Production build:

```powershell
npm run build
npm start
```

Copy `.env.example` to `.env.local` to override defaults.

| Variable                          | Purpose                                                      | Default                   |
| --------------------------------- | ------------------------------------------------------------ | ------------------------- |
| `NEXT_PUBLIC_SITE_URL`            | Canonical URL for metadata, sitemap and robots               | `http://localhost:3000`   |
| `NEXT_PUBLIC_API_BASE_URL`        | Backend origin (inlined at build time)                       | page host name, port 8000 |
| `NEXT_PUBLIC_ENABLE_DEV_PREVIEWS` | Expose `/dev/viewer-preview` in production builds (keep off) | `false`                   |

## Scripts

| Script                 | What it does                                     |
| ---------------------- | ------------------------------------------------ |
| `npm run dev`          | Dev server with Turbopack                        |
| `npm run build`        | Production build                                 |
| `npm start`            | Serve the production build                       |
| `npm run typecheck`    | Generate route types, then `tsc --noEmit`        |
| `npm run lint`         | ESLint (Next core-web-vitals + TypeScript rules) |
| `npm run format`       | Prettier write (with Tailwind class sorting)     |
| `npm run format:check` | Prettier check                                   |
| `npm run check`        | typecheck + lint + format:check                  |
| `npm run test:e2e`     | Playwright end-to-end tests (see below)          |

## Routes

| Route                      | Purpose                                                                                               |
| -------------------------- | ----------------------------------------------------------------------------------------------------- |
| `/`                        | Landing page: hero, 7-stage pipeline, technology, interface concept, research background, limitations |
| `/research`                | Research summary taken from the project report only                                                   |
| `/dashboard`               | Real counts (total, drafts, ready, photos), recent inspections, pipeline and backend status           |
| `/inspections`             | History with search, status filter, sort, pagination and delete confirmation                          |
| `/inspections/new`         | Details, new or saved vehicle, photos with per-file progress; retry-safe save                         |
| `/inspections/[id]`        | Details (editable), status, photos (add/delete while draft), analysis request and stored results      |
| `/inspections/[id]/report` | Create a report from a finished analysis, list versions, download the PDF                             |
| `/login`, `/register`      | Real sign-in and registration, password visibility toggle, return to the requested page               |
| `/settings`                | Profile name, password change, sign out everywhere, saved vehicles, account deletion                  |
| `/dev/viewer-preview`      | Component preview with synthetic fixtures (404 in production)                                         |

## Project structure

```
src/
  app/
    (marketing)/       landing + research (public header/footer)
    (auth)/            login, register (noindex)
    (app)/             dashboard, inspections, settings (app shell, noindex)
    dev/               fixture-based component preview (dev only)
    layout.tsx, globals.css, robots.ts, sitemap.ts, icon.svg, error/not-found
  components/
    ui/                button, card, input, label, badge, switch, slider, sheet, ...
    feedback/          status badge, empty/error state, notice, stat card
    layout/            header, footer, app shell, logo, page header
    motion/            reduced-motion-aware reveal
    pipeline/          pipeline timeline + integration status list
  features/
    marketing/         landing page sections
    research/          report-derived content
    auth/              schemas, forms, SessionProvider (session restore, sign-in/out)
    inspections/       constants, schema, local image checks, form, list, detail, private images
    settings/          account settings
    results/           types, COCO RLE utilities, mask overlay, viewer, finding cards, fixtures
  lib/                 utils, site config, pipeline stage definitions
  lib/api/             typed API client (cookies + CSRF + refresh), endpoints, zod schemas, hooks
e2e/                   Playwright specs and the isolated test backend launcher
```

## Honesty rules built into the UI

- **Pipeline status** (`src/lib/pipeline.ts`): each stage carries an explicit state such as
  `not_trained`, `not_calibrated` or `data_pending`, shown on the dashboard and in the viewer.
- **Severity** is never categorised. No thresholds exist, so the viewer can show only a
  measured damage ratio (|damage ∩ part| / |part|) marked "Not calibrated".
- **Cost** is shown as "Cost model unavailable" or "Not estimable", never as a number. Costs are
  not summed across images, because the pipeline does not yet aggregate damage across images.
- **No damage found** is worded as "no damage detected in this image", not "vehicle undamaged".
- **Analysis** is never simulated: requesting it shows the API's `503` message, "Automated damage
  analysis is not available yet. Your inspection and photographs have been saved successfully."
- **Photos** are uploaded only when an inspection is saved and are displayed from the API with
  the session cookie (short-lived object URLs), never from a public URL.

## Sessions and security

- Authentication uses HttpOnly cookies set by the API; JavaScript never sees session tokens and
  nothing secret is written to `localStorage` or `sessionStorage`. The CSRF token is kept in memory.
- `SessionProvider` restores the session on page load, refreshes once on `401` and returns to
  `/login?reason=expired` when the session has ended. Signing out clears the in-memory state;
  protected pages are remounted per user so no previous user's data survives.
- Route protection in the browser is a convenience. The backend enforces every permission.

## End-to-end tests (Playwright)

```powershell
npm run test:e2e
```

The config (`playwright.config.ts`) starts:

- an isolated backend (`e2e/start-backend.mjs`) on port **8100** with its database, uploads and
  signing key in `<OS temp>/autoinspect-e2e` (wiped at the start of each run; `backend/data`
  is never touched), and
- a production build of the frontend in `.next-e2e` on port **3100**.

It uses the installed **Microsoft Edge** (`channel: "msedge"`), so no browser download is
needed. `E2E_BROWSER_CHANNEL=chrome` uses Google Chrome instead. Test photos are synthetic
canvas images generated during the run.

Covered: registration, login, invalid login, password policy, inspection creation with a new and
a saved vehicle, photo upload, detail view, analysis-unavailable message, reload persistence,
history search and filter, dashboard counts, deletion with confirmation, logout, protected-route
redirects, invalid photo files, ended sessions, backend outage and two-user isolation.

## Synthetic fixtures

`src/features/results/fixtures/synthetic.ts` produces watermarked SVG images and hand-drawn
masks for exercising the viewer. They are:

- only importable from `src/app/dev/**` (enforced by an ESLint `no-restricted-imports` rule);
- rendered only at `/dev/viewer-preview`, which returns 404 in production unless
  `NEXT_PUBLIC_ENABLE_DEV_PREVIEWS=true`;
- labelled "Synthetic fixture" on every image and card.

`src/features/results/lib/rle.ts` decodes and encodes COCO RLE (column-major, compatible with
`pycocotools`) so real model output can be rendered once the backend exists.

## Accessibility

Semantic landmarks and one `h1` per page, a skip link, visible `:focus-visible` outlines,
labelled form fields with `aria-describedby` errors, focus moved to the first invalid field or
the result summary, keyboard-operable dropzone, Radix-based dialogs, switches and sliders,
and animations disabled under `prefers-reduced-motion`.

## Deferred to later phases

Model inference (parts, damage) · association, severity calibration and cost model ·
email verification and password reset · light theme ·
unit-test runner. See [`../docs/DEVELOPMENT_ROADMAP.md`](../docs/DEVELOPMENT_ROADMAP.md).
