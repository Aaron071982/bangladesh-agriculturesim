# Local demonstration pack

Tonight’s demo is the geographic foundation of the Bangladesh National Agricultural
Digital Twin on localhost. It is not a public deployment, not government-certified, and
not scientifically validated.

| Document | Purpose |
| --- | --- |
| [DEMO_QUICKSTART.md](DEMO_QUICKSTART.md) | Launch command and URLs |
| [DEMO_RELIABILITY.md](DEMO_RELIABILITY.md) | Pre-pitch preflight & mid-pitch fallback checklist |
| [DEMO_SCRIPT.md](DEMO_SCRIPT.md) | Nontechnical walkthrough |
| [DEMO_FEATURE_STATUS.md](DEMO_FEATURE_STATUS.md) | Working vs planned |
| [DEMO_DATA_SOURCES.md](DEMO_DATA_SOURCES.md) | Datasets used in the demo |
| [DEMO_ARCHITECTURE.md](DEMO_ARCHITECTURE.md) | Short system diagram |
| [DEMO_TROUBLESHOOTING.md](DEMO_TROUBLESHOOTING.md) | Common failures |
| [ROADMAP.md](ROADMAP.md) | Development roadmap |
| [NATIONAL_TERRAIN_RESEARCH.md](NATIONAL_TERRAIN_RESEARCH.md) | Stage 2D-D research |
| [DEVELOPMENT_PRIORITIES.md](DEVELOPMENT_PRIORITIES.md) | Priority order |

Launch (current source UI, no production web rebuild):

```bash
make demo-web-dev
open http://127.0.0.1:3000/map
```

Confirm the banner says **Phase 2 — Engineering Validated**. Stop the host frontend with
`make demo-web-dev-down`. The older `make demo-up` path remains available and unchanged.
