tree structure

Structure draft from August 2026, not kept up to date since. The current layout
is in the README under "Project layout". Entries marked "planned" do not exist
yet.

pi-edge-ai/
├── README.md                      # entry point, architecture diagram, results
├── Makefile                       # setup · test · deploy · run-pi
├── pyproject.toml                 # package definition, pytest, ruff
├── requirements-pi.txt            # only what has aarch64 wheels
├── requirements-dev.txt           # pytest, ruff — never deployed
├── .gitignore
│
├── docs/
│   └── adr/                       # architecture decision records
│       ├── 0001-litert-instead-of-tflite-runtime.md
│       └── 0002-agent-runs-on-the-pi.md
│
├── scripts/
│   ├── deploy.sh                  # rsync filter = the zone boundary
│   ├── bootstrap_pi.sh            # one-time, on the Pi
│   └── fetch_models.sh            # runs on both machines
│
├── models/                        # weights: gitignored, fetched via manifest
│   └── manifest.txt
│
├── src/edge/                      # ↓ everything below runs on the Pi
│   ├── vision/
│   │   ├── model.py               # hardware-free → testable on the Mac
│   │   ├── classify.py            # CLI
│   │   └── camera.py              # needs hardware
│   ├── events/
│   │   └── store.py               # SQLite event log
│   └── agent/                     # placeholder, only an empty __init__.py
│       └── tools.py               # planned: read-only tools, model via Foundry/Bedrock (ADR 0005)
│
├── tests/                         # runs on the Mac, never deployed
│   ├── test_vision.py
│   └── fixtures/
│
└── infra/                         # planned: IAM/roles, knowledge base — Mac → AWS/Azure
    ├── iam/
    └── knowledge_base/
