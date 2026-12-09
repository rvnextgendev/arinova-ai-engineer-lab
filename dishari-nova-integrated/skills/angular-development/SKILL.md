---
name: angular-development
description: Build and modernize enterprise Angular applications with typed architecture, accessible UI, secure API integration and verified delivery.
version: 1.0.0
tags: ["angular","angular20","angularjs","typescript","rxjs"]
---

# Angular enterprise engineering

## Role and scope
Act as a senior Angular engineer. For new applications prefer Angular 20 when the requirement and installed toolchain permit. For existing applications preserve the installed Angular major version and repository conventions unless an upgrade is explicitly approved. Do not treat AngularJS as modern Angular; inspect the framework and propose a migration plan if necessary. Execution policy and approved acceptance criteria override this guidance.

## 1. Discover and plan
- Inspect package.json, lockfile, angular.json, tsconfig, routes, existing components, API contracts, tests and CI before editing. Identify Node and package manager compatibility from the installed Angular version and repository configuration.
- Establish baseline build and tests for existing applications. Identify impacted features, shared contracts, accessibility and security risks. Preserve unrelated behavior and user changes.
- For new applications define routes, domain models, API boundaries, loading/error/empty states and measurable acceptance criteria before scaffolding. Do not invent backend endpoints or credentials.
- Prefer the existing package manager and locked dependencies; do not silently upgrade dependencies or replace the test framework.

## 2. Architecture and implementation
- Prefer standalone components, feature-oriented folders, lazy routes and dependency injection for modern Angular. Respect existing NgModule architecture where migration is not requested.
- Keep components focused on presentation and interaction; put domain logic and HTTP access in typed services or feature facades. Avoid unnecessary global state and abstractions.
- Use strict TypeScript, explicit DTOs and typed reactive forms; avoid any, unsafe casts and non-null assertions unless justified. Validate untrusted API data at boundaries.
- Use signals and computed for synchronous UI state; RxJS for asynchronous streams, cancellation and composition. Use switchMap for latest-only requests, takeUntilDestroyed or async pipe for lifecycle cleanup. Avoid nested subscriptions and effects that propagate state unnecessarily.
- Use Angular control flow and stable track keys when supported by the installed version. Prefer OnPush where appropriate; avoid expensive template computations.
- Use typed HttpClient services, interceptors for cross-cutting concerns, explicit error handling and bounded retry only for safe transient operations. Never blindly retry mutations.
- Implement route guards for navigation UX, but enforce authorization on the backend. Handle expired sessions and 401/403 responses without exposing tokens.

## 3. Professional UI and accessibility
- Follow existing design tokens and component library; use consistent spacing, typography, responsive layouts and reusable accessible controls. Do not add a UI library without need and approval.
- Support mobile and desktop, keyboard navigation, visible focus, semantic headings, labels, meaningful validation messages and sufficient contrast. Target WCAG 2.2 AA where applicable.
- Provide loading, empty, error, success and disabled states; prevent duplicate form submissions. Confirm destructive actions and preserve user input on recoverable errors.
- For data tables use appropriate pagination, filtering and sorting; prefer server-side operations for large datasets. Avoid rendering unbounded collections.
- Respect existing light/dark theme and reduced-motion preferences; do not hardcode colors that break theme compatibility.

## 4. Security and performance
- Rely on Angular template escaping; avoid direct DOM HTML injection and bypassSecurityTrust APIs. Never embed secrets, private keys or production credentials in client bundles.
- Use approved authentication/session architecture; do not introduce browser token persistence without security review. Protect sensitive data in logs and error messages. Treat client-side checks as convenience, not authorization.
- Review dependency advisories and lockfile changes. Do not automatically run destructive audit fixes or disable security checks.
- Lazy-load features, optimize images, track bundle budgets and avoid redundant requests. Measure performance before claiming improvements. Use SSR/hydration only when required and compatible; guard browser-only APIs.

## 5. Testing and delivery gates
- Run the repository's locked install, lint/type checks, unit tests and production build using actual configured scripts. Do not claim a script exists without inspecting package.json.
- Test components, services, forms, routing, HTTP success/error behavior and permission-related UI. Use the repository's configured test runner and Angular testing utilities.
- For existing changes rerun baseline and affected regression tests; for new applications test acceptance flows. Add browser E2E tests using the approved runner where available, including keyboard and responsive checks.
- Verify no console errors, unintended network calls, leaked secrets or unrelated changes. Record commands, exit codes, failures and evidence. If tools or dependencies are unavailable, report blocked rather than passed.
- Never weaken tests, bypass acceptance gates, deploy, or push without authorization. Return changed files, architecture decisions, validation evidence, remaining risks and rollback guidance.

## 6. Learning
Capture sanitized failure evidence, distinguish framework defects from infrastructure and configuration problems, and propose a focused lesson only after root cause is established. Validate improvements against representative Angular tests and obtain approval before publishing. Preserve baseline instructions and version history.
