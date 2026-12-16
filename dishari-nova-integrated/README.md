# Dishari Nova integrated local lab

**Current unified demonstration branch:** `integration/nova-v07`.

Start with the [Beginner user, setup and acceptance guide](USER-GUIDE.md). For a printable copy, see the [PDF user and setup guide](docs/Dishari_Nova_User_Setup_and_Role_Guide.pdf). It consolidates the Windows checkout/worktree instructions, setup options, all seven demo accounts, permission matrix, hands-on workflows, monitoring, GitHub pilot, troubleshooting and presentation checklist. Older runbooks and sprint notes describe historical stages and may use an older branch or SDK; the user guide takes precedence for current setup.

The unified launcher uses Python 3.11 and, for the Employee Management reference application, .NET 10. The factory is available at http://127.0.0.1:8795. Local demo login is enabled by default. Docker, Ollama and the optional monitoring and worker images are needed for their respective live scenarios. Use synthetic requirements and dedicated demo repositories only; this is not a production or tenant-isolated service.

## Management presentations
Open Management in the dashboard or http://localhost:8795/presentation. The original briefing is at /presentation/original. Both HTML files are also available offline under docs/. Future sprints are proposals, not completed capabilities. Run validate.ps1 -SkipBrowser for regression and validate.ps1 with running services for browser checks. SQLite security remediation and full Windows acceptance remain pending.

## V0.8 Observability & Cost Intelligence

See [the observability runbook](OBSERVABILITY-RUNBOOK.md) for the optional monitoring
stack, startup commands, measured provider usage, rate-based job costing, budget
alerts and validation. Existing flows and review gates remain unchanged.

The unified launchers now enable local SQLite demo login by default. Sign in as admin/admin for the complete existing workflows, or use the manager, management, developer, qa, devops and release accounts (username equals password) for assigned menus and scoped read-only observability. These are localhost demo credentials, not production auth. See the runbook for the permission matrix.

## Mission Control navigation

The same studios now appear in three navigation modes: **My Workspace** (role-specific priorities, pinned and recent studios), **Mission Control** (lifecycle navigation with live local job tracking for administrators), and **All Studios** (the full authorized catalog). Search with Ctrl+K, pin studios with the star, and collapse the sidebar for additional workspace. Your preferences are stored locally per demo account. Admin job history, approval counts and lifecycle evidence come from the existing local job and requirement stores; restricted accounts still receive only their existing scoped aggregate observability. Service checks are on demand. The current navigation instructions are in the Markdown user guide; the printable PDF describes the earlier interface.

## Optional adaptive model routing

See Model Routing Policy Studio in the admin navigation. See the [user guide](USER-GUIDE.md#model-routing-policy-studio-optional) for configuring rules, previewing a failure path and inspecting actual model-switch evidence. Disabled by default; only model `auto` opts in.
