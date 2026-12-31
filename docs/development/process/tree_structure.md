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
│   ├── config.py                  # private env files, shared by agent and MQTT
│   ├── events/
│   │   ├── demo.py                # invented events for trying the tools
│   │   └── store.py               # SQLite event log
│   └── agent/                     # LLM agent, see docs/agent.md
│       ├── config.py              # provider settings from a private env file
│       ├── provider.py            # Agents SDK model for Azure Foundry or Bedrock
│       ├── check.py               # end-to-end check with one tool call
│       ├── ask.py                 # agent loop and command line
│       ├── tracing.py             # one JSON line per run
│       ├── evaluation/            # questions with known answers, scoring, report
│       ├── tools.py               # read-only tools over the event log
│       └── schemas/               # one JSON contract per tool
│
├── tests/                         # runs on the Mac, never deployed
│   ├── test_vision.py
│   └── fixtures/
│
└── infra/                         # planned: IAM/roles, knowledge base — Mac → AWS/Azure
    ├── iam/
    └── knowledge_base/
