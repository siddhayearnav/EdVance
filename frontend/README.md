# EDVANCE frontend

The web app for students, loan managers and administrators. Built with Next.js 16 (App Router), React 19, TypeScript and Tailwind CSS 4.

## Run it

Start the API first (see [docs/SETUP.md](../docs/SETUP.md)), then:

```bash
npm install
npm run dev
```

Open http://localhost:3000. The Next.js server forwards `/api/*` to the API at `BACKEND_URL` (default `http://localhost:8000`). A production build reads `BACKEND_URL` at build time, so rebuild when the address changes.

## Check a change

```bash
npm run lint
npx tsc --noEmit
npm run build
```

There is no frontend test suite yet.

## Where things are

| Path | Contents |
|---|---|
| `app/(auth)/` | Sign in, register and password reset |
| `app/student/`, `app/manager/`, `app/admin/` | One portal per role |
| `components/ui/` | Buttons, cards, dialogs and other basics |
| `components/` (other folders) | Parts used by one portal or shared between them |
| `lib/api.ts` | Requests to the API |
| `lib/auth.tsx` | The signed-in user |
| `hooks/`, `types/` | Data loading hook and shared types |

The API enforces permissions. Role checks in this app only decide what to show.
