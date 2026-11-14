---
name: bulletproof-react
description: Structure CureMenu's Faz 2 React and React Native code — feature-first folders, unidirectional shared to features to app flow, no cross-feature imports, no barrel files, colocated tests. Use when creating or organizing files in the Next.js (B2B) or Expo (B2C) apps. Never applies to the frozen legacy frontend/ directory; stack choices belong to karpathy-minimalism.
---

# Bulletproof React (CureMenu Faz 2)

Adapted from `alan2207/bulletproof-react`. This is an **architecture** skill: where files go and which direction imports may flow.

## Scope — read this first

**Applies to:** the Faz 2 applications only — B2B web (Next.js + Tailwind + Shadcn) and B2C mobile (Expo + NativeWind).

**Never applies to:** `frontend/`. That is the frozen Faz 1 legacy surface — plain HTML pages and ES6 modules loaded straight by the browser, no `package.json`, no bundler, no build step. It receives bug fixes and security patches only. Do not restructure it, do not introduce this layout into it, do not add a build step to it.

**Not yet live:** at the time of writing there is no React code and no `package.json` in this repo. The first Faz 2 file is a skeleton decision — run `mentor-architect` before creating it.

## What this skill does not own

Stack decisions — Next.js, Shadcn, Expo, NativeWind, and the "no UI/animation library bloat" rule — belong to `karpathy-minimalism` under *Faz 2 frontend*. Do not restate or relitigate them here. This skill covers structure and data flow; that one covers what you are allowed to install.

## 1. Top-level layout

```
src/
├── app/          # routes, providers, root layout  (Next.js: app router)
├── assets/       # static files
├── components/   # shared components used by more than one feature
├── config/       # env vars, global constants
├── features/     # feature-scoped modules — most code lives here
├── hooks/        # shared hooks
├── lib/          # preconfigured third-party clients (api client, date, analytics)
├── stores/       # global state, only when it is genuinely global
├── testing/      # test utils, mocks
├── types/        # shared types
└── utils/        # shared pure helpers
```

## 2. A feature owns its slice

```
src/features/menu-plan/
├── api/          # request functions + query hooks for this feature
├── components/   # components used only by this feature
├── hooks/
├── stores/
├── types/
└── utils/
```

Create **only the subfolders the feature actually needs**. An empty `stores/` is noise.

Rule of thumb: a component used by one feature lives in that feature. It only moves to `src/components/` when a second feature genuinely needs it — not in anticipation.

## 3. Unidirectional flow — the rule that keeps this from rotting

```
shared (components, hooks, lib, utils)  →  features  →  app
```

Imports flow one way only:

- `app/` may import from `features/` and from shared.
- `features/` may import from shared.
- Shared code imports from neither.
- **A feature never imports from another feature.** If two features need to talk, compose them at the `app/` level and pass data down.

Enforce it in ESLint rather than by discipline:

```js
// eslint.config.js
'import/no-restricted-paths': ['error', { zones: [
  { target: './src/features', from: './src/app' },
  { target: './src/features/menu-plan', from: './src/features', except: ['./menu-plan'] },
  { target: ['./src/components', './src/hooks', './src/lib', './src/utils'], from: ['./src/features', './src/app'] },
]}],
```

Add a zone per feature as features are created.

## 4. Imports and files

- **No barrel files.** Do not add `index.ts` re-export hubs; they defeat tree-shaking and create import cycles. Import from the concrete path.
- Use absolute imports (`@/features/menu-plan/api/get-plan`), not `../../../`.
- One component per file, named after the file.
- Colocate the test next to the unit it tests (`get-plan.test.ts` beside `get-plan.ts`).
- Keep files small — the repo's 800-line ceiling applies here too, and components should be far under it.

## 5. State — pick the narrowest kind that works

In order of preference:

1. **Component state** (`useState`, `useReducer`) — default; keep it local until it cannot be.
2. **Server cache state** — data from the CureMenu API is *cached server state*, not app state. It belongs in a query library, not in a global store. Never hand-copy a fetched menu into a global store.
3. **URL state** — filters, tabs, selected profile. Survives refresh and is shareable.
4. **Global state** (`src/stores/`) — only for genuinely cross-cutting concerns (session, theme). Adding a global store is an architecture decision: `mentor-architect` first.

Form state belongs to the form library; validate with a schema, not with hand-written `if`s scattered through handlers.

## 6. CureMenu-specific constraints the frontend inherits

These come from the backend contract and do not relax in Faz 2:

- **Zero-PHI.** No disease, medication, allergy, lab value, chat content, or raw account id in analytics events, breadcrumbs, `console.log`, or error-reporting payloads. Log identifiers and counts, never content.
- **Turkish copy stays consistent with `src/messages.py`.** The backend owns user-facing wording; the client renders what it is given rather than inventing a parallel Turkish string table.
- **Fail-closed is visible, not hidden.** A `422` from the safety pipeline means the content was refused. Show the refusal; never fall back to rendering an unchecked draft, and never retry blindly to get past it.
- **Turkish domain vocabulary** (`telefon`, `profil`, `kimin_icin`, `hedef`) is kept in types and API models — do not translate field names.
- **No API key, service token, or secret in client code or in `NEXT_PUBLIC_*` / `EXPO_PUBLIC_*` variables.** Those are public by definition.

## 7. The API layer

One configured client in `src/lib/api-client.ts` — base URL, auth header, error normalization, in one place. Feature `api/` folders use that client and export a typed request function plus its query hook. No raw `fetch` in a component.

## Self-check

1. Does any import cross from one feature into another?
2. Did I add an `index.ts` barrel?
3. Is fetched server data being copied into a global store?
4. Could any logged or reported payload contain PHI?
5. Is a component in `src/components/` used by exactly one feature?
6. Did I install a UI or animation library beyond Tailwind/Shadcn? (`karpathy-minimalism` says no.)

```bash
npm run lint && npm run typecheck && npm test
```
