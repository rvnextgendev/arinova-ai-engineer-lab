"""Static roadmap: implementation maturity, not live health or release commitments."""
from html import escape
FEATURES=[
  [
    "Architecture",
    "Persistent architect memory",
    "Foundation",
    "Reuse previous decisions and validated lessons.",
    "Dedicated searchable memory explorer and knowledge governance."
  ],
  [
    "Architecture",
    "Architecture decision records",
    "Foundation",
    "Explain why a technology or design was selected.",
    "Interactive ADR history and comparison."
  ],
  [
    "Agent Studio",
    "LangGraph and multi-agent coordination",
    "Foundation",
    "Coordinate specialist agents through a shared workflow.",
    "Interactive graph with node-level execution and agent handoffs."
  ],
  [
    "Agent Studio",
    "Live agent activity",
    "Coming soon",
    "See what agents are doing while a task runs.",
    "SSE event streaming and live logs."
  ],
  [
    "Development",
    "OpenHands coding and correction",
    "Integration required",
    "Generate and revise application code with human review.",
    "Verify live Docker execution and candidate promotion."
  ],
  [
    "Development",
    "Source code explorer",
    "Coming soon",
    "Review generated files and changes without leaving Studio.",
    "Read-only file browser and side-by-side diffs."
  ],
  [
    "RAG",
    "HR policy hybrid retrieval",
    "Integration required",
    "Find policy evidence using keyword and vector search.",
    "Live Ollama and pgvector configuration; retrieval visualization."
  ],
  [
    "RAG",
    "Retrieval explorer",
    "Coming soon",
    "Explain chunks, embeddings, RRF ranks and citations.",
    "Interactive retrieval diagnostics."
  ],
  [
    "Quality",
    "Automated tests and human approval",
    "Foundation",
    "Verify reference behavior before delivery.",
    "Expand test coverage for generated applications."
  ],
  [
    "Quality",
    "LLM judge and correction",
    "Integration required",
    "Identify quality gaps and request candidate revisions.",
    "Live model verification and dedicated score dashboard."
  ],
  [
    "Observability",
    "Prometheus, Grafana and OpenTelemetry",
    "Integration required",
    "Measure latency, failures and trace execution.",
    "Start and verify monitoring services."
  ],
  [
    "Observability",
    "Model usage and cost analytics",
    "Coming soon",
    "Compare token consumption and provider efficiency.",
    "Aggregate model usage and configurable pricing."
  ],
  [
    "Reliability",
    "Retry, DLQ and checkpointing",
    "Foundation",
    "Resume failed workflows and preserve progress.",
    "Dedicated recovery history and failure explorer."
  ],
  [
    "Reliability",
    "Distributed job scheduling",
    "Coming soon",
    "Scale concurrent project execution safely.",
    "Durable queue, leases, idempotency and worker monitoring."
  ],
  [
    "Security",
    "OIDC and owner-level access",
    "Integration required",
    "Restrict actions and project access by identity.",
    "Verify identity provider and role mapping."
  ],
  [
    "Security",
    "Enterprise tenant isolation",
    "Coming soon",
    "Separate organizational data and enforce governance.",
    "Tenant model, database RLS and security audit dashboard."
  ],
  [
    "Delivery",
    "Local Git artifact delivery",
    "Foundation",
    "Create traceable versioned project artifacts.",
    "Dedicated delivery history UI."
  ],
  [
    "Delivery",
    "Remote Git and pull requests",
    "Integration required",
    "Submit reviewed artifacts for team collaboration.",
    "Configure destination repository and verify credentials and PR creation."
  ],
  [
    "Delivery",
    "Automated deployment",
    "Coming soon",
    "Deliver approved applications to target environments.",
    "Environment adapters, deployment gates and rollback."
  ],
  [
    "Learning",
    "Continuous learning memory",
    "Foundation",
    "Reuse validated lessons in future projects.",
    "Feedback console and searchable reusable skills."
  ],
  [
    "Platform",
    "Unified ten-studio navigation",
    "Coming soon",
    "Provide a single workspace for the engineering lifecycle.",
    "Dedicated integrated studio screens."
  ],
  [
    "Platform",
    "Employee leave reference application",
    "Foundation",
    "Demonstrate a non-AI .NET and Angular application.",
    "Expand runtime features and integrated launch experience."
  ]
]
def render():
    cards=[]
    for studio,name,status,benefit,next_step in FEATURES:
        css={"Foundation":"foundation","Integration required":"integration","Coming soon":"soon"}[status]
        cards.append(f'<article class="road-card" data-state="{css}"><small>{escape(studio)}</small><h3>{escape(name)}</h3><span class="road-badge {css}">{escape(status)}</span><p><b>Benefit:</b> {escape(benefit)}</p><p><b>Next:</b> {escape(next_step)}</p></article>')
    return """<style>.road-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(245px,1fr));gap:14px}.road-card{border:1px solid #cbd5e1;border-radius:10px;padding:16px}.road-card h3{margin:8px 0;font-size:18px}.road-card p{font-size:14px;line-height:1.5}.road-badge{display:inline-block;border-radius:5px;padding:5px 8px;font-size:12px;font-weight:bold}.foundation{background:#dcfce7;color:#166534}.integration{background:#fef3c7;color:#92400e}.soon{background:#e2e8f0;color:#334155}@media print{body>section:not(#roadmap),body>h1,body>p,body>nav,#roadmap button{display:none!important}.road-card{break-inside:avoid}}</style><section id="roadmap"><h2>Feature roadmap &amp; coming soon</h2><p>Extensible A–Z foundation prototype. Status describes implementation maturity, not live service health or production certification. No promised release dates.</p><p>Foundation: basic code exists. Integration required: external configuration or live verification needed. Coming soon: planned extension, not an available feature.</p><button onclick="filterRoad('all')">All features</button><button onclick="filterRoad('foundation')">Foundation</button><button onclick="filterRoad('integration')">Integration required</button><button onclick="filterRoad('soon')">Coming soon</button><button onclick="filterRoad('all');window.print()">Print roadmap / PDF</button><div class="road-grid">"""+"".join(cards)+"""</div></section><script>function filterRoad(state){document.querySelectorAll('.road-card').forEach(x=>x.hidden=state!=='all'&&x.dataset.state!==state)}</script>"""
