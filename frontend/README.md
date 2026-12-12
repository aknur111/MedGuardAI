# MedGuard frontend

The web application for the three roles of FR-01: Doctor, Patient and Administrator.
Next.js 16 (App Router) with TypeScript. Built in [MED-26](https://medguard.youtrack.cloud/issue/MED-26).

## Run

Requires Node.js 20.9 or newer.

```bash
cd frontend
npm install
npm run dev
```

Open http://localhost:3000. By default the app runs in **demo mode**: any login and password sign in with the role chosen on the sign-in screen, and the screens show fake data.

To sign in against the backend, start the API (see the main README) and run:

```bash
NEXT_PUBLIC_USE_MOCKS=false npm run dev
```

The API must allow the origin `http://localhost:3000` (`CORS_ORIGINS`, already the default of the backend).

| Variable | Default | Meaning |
| --- | --- | --- |
| `NEXT_PUBLIC_API_URL` | `http://127.0.0.1:8000` | Where the API runs |
| `NEXT_PUBLIC_USE_MOCKS` | `true` | `false` signs in through `POST /auth/login` |

Copy `.env.example` to `.env.local` to keep your own values.

## Checks

```bash
npm run lint    # ESLint
npm run build   # type check and production build
```

## Structure

| Path | What it holds |
| --- | --- |
| `src/app/login` | Sign-in screen (prototype page 1) with the role choice |
| `src/app/doctor`, `src/app/patient`, `src/app/admin` | The screens of each role; the layout lets only that role in |
| `src/components/RoleShell.tsx` | Header, navigation of the role, user and sign-out |
| `src/components/Screen.tsx` | Frame of a screen that later tasks fill in |
| `src/lib/api.ts` | API client: sign-in, current user, sign-out; later screens add their calls here |
| `src/lib/session.ts` | The session in browser storage ("Remember me" keeps it after the tab is closed) |
| `src/lib/roles.ts` | Roles, their home pages and navigation |
| `src/lib/mock.ts` | Fake data for demo mode |
| `src/app/globals.css` | Colour tokens from the prototype palette |

## How the role check works

The session (token, role, name) is kept in `sessionStorage`, or in `localStorage` with "Remember me". Each role's layout renders its page hidden until the browser has read the session: without a session it goes to `/login`, with another role to that role's home. This only decides what is shown; the backend checks the role on every API call (FR-01).

If the chosen role on the sign-in screen does not match the account, the session is closed and a message asks to choose the right role.

The backend refreshes the token in the `X-Session-Token` response header; the API client stores the new token.
