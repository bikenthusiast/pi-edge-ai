# Targets are grouped by WHERE they run. Everything above `deploy` is Mac-only.
.PHONY: help check-python setup models test lint bench bootstrap-pi bench-pi deploy deploy-dry run-pi test-pi pipeline pipeline-mqtt pipeline-preview mqtt-watch gesture-sim report agent-check ask-pi eval-pi ssh clean

PY      ?= python3.12
include pi.env      # PI_HOST, PI_PATH, PI_DEVICE — edit there, not here
# Before the export, which would define it as empty.
PREVIEW_PORT ?= 8090
export PI_HOST PI_PATH PREVIEW_PORT

help:
	@grep -hE '^[a-z-]+:.*?## .*$$' $(MAKEFILE_LIST) | \
	 awk 'BEGIN{FS=":.*?## "}{printf "  \033[36m%-12s\033[0m %s\n", $$1, $$2}'

######################
#  Workflow for Mac  #
######################

check-python:
	@command -v $(PY) >/dev/null 2>&1 || { \
	  printf 'Error: %s not found.\n  uv python install 3.12\n  make setup PY=$$(uv python find 3.12)\n' '$(PY)'; \
	  exit 1; }
	@$(PY) -c "import sys,platform; \
	  sys.version_info >= (3,11) or sys.exit(f'Error: need Python >= 3.11, got {platform.python_version()} at {sys.executable}'); \
	  print(f'Using Python {platform.python_version()} ({platform.machine()})')"

setup: check-python  ## create the dev venv on the Mac
	$(PY) -m venv .venv
	.venv/bin/pip install -U pip
	.venv/bin/pip install -r requirements-dev.txt -e .
	@.venv/bin/python -c "import platform; \
	  print('Note: x86_64 — LiteRT inference tests will skip, they run on the Pi.') \
	  if platform.machine() != 'arm64' else \
	  print('arm64 — optional: pip install -r requirements-mac-extra.txt')" 

models:  ## download model weights (not in git)
	bash scripts/fetch_models.sh

test:  ## run the Mac-side test suite (hardware tests skipped)
	.venv/bin/python -m pytest -q

lint: 
	.venv/bin/ruff check src tests

bench:  ## compare all models in models/ (needs LiteRT — use bench-pi on Intel Macs)
	@.venv/bin/python -c "import ai_edge_litert" 2>/dev/null || { \
	  echo "LiteRT is unavailable here (macOS x86_64 has no wheels)."; \
	  echo "Run the comparison on the Pi instead:  make bench-pi"; \
	  exit 1; }
	.venv/bin/python -m edge.vision.benchmark models/*.tflite --runs 20


# --- Mac -> Pi -------------------------------------------------------------
deploy-dry:  ## show what deploy would copy, without copying
	bash scripts/deploy.sh --dry-run --itemize-changes

deploy: test  ## sync src/ + models/ to the Pi (runs tests first)
	bash scripts/deploy.sh

clean:
	find . -name __pycache__ -type d -exec rm -rf {} + 2>/dev/null || true
	rm -rf .pytest_cache .ruff_cache

###############################
#  Workflow for Raspberry Pi  #
###############################

bootstrap-pi:  ## one-time setup on the Pi, after the first deploy
	ssh $(PI_HOST) 'cd $(PI_PATH) && bash scripts/bootstrap_pi.sh'

bench-pi:  ## compare all models in models
	ssh $(PI_HOST) 'cd $(PI_PATH) && .venv/bin/python -m edge.vision.benchmark models/*.tflite --runs 20'

run-pi:  ## run the classifier on the Pi over SSH
	ssh $(PI_HOST) 'cd $(PI_PATH) && .venv/bin/python -m edge.vision.classify samples/parrot.jpg'

test-pi:  ## run the full suite ON the Pi, including hardware tests
	ssh $(PI_HOST) 'cd $(PI_PATH) && .venv/bin/python -m pytest -q -m "not hardware"'
	ssh $(PI_HOST) 'cd $(PI_PATH) && .venv/bin/python -m pytest -q -m hardware'

pipeline:  ## run the live pipeline ON the Pi for 60 s
	ssh $(PI_HOST) 'cd $(PI_PATH) && .venv/bin/python -m edge.vision.pipeline --max-seconds 60'

pipeline-mqtt:  ## run the live pipeline ON the Pi for 60 s and publish via MQTT
	ssh $(PI_HOST) 'cd $(PI_PATH) && .venv/bin/python -m edge.vision.pipeline --max-seconds 60 --mqtt-host localhost --device $(PI_DEVICE)'

pipeline-preview:  ## 60 s live pipeline + MQTT + browser preview at http://localhost:8090 (PREVIEW_PORT)
	ssh -L $(PREVIEW_PORT):localhost:$(PREVIEW_PORT) $(PI_HOST) 'cd $(PI_PATH) && .venv/bin/python -m edge.vision.pipeline --max-seconds 60 --mqtt-host localhost --device $(PI_DEVICE) --preview-port $(PREVIEW_PORT)'

# A device and a database of its own: simulated gestures stay out of events.db, and
# their ids cannot make a consumer drop a real gesture as a duplicate.
GESTURE ?= swipe_up
gesture-sim:  ## play synthetic gesture(s) ON the Pi and publish them, e.g. GESTURE=swipe_up,swipe_down
	ssh $(PI_HOST) 'cd $(PI_PATH) && .venv/bin/python -m edge.gesture.run --source synthetic --script $(GESTURE) --realtime --mqtt-host localhost --device $(PI_DEVICE)-sim --db gesture-sim.db'

mqtt-watch:  ## follow all edge/# MQTT messages on the Pi's broker
	ssh -t $(PI_HOST) 'mosquitto_sub -h localhost -t "edge/#" -v'

report:  ## show the last 24 h of events from the Pi
	ssh $(PI_HOST) 'cd $(PI_PATH) && .venv/bin/python -m edge.events.report --hours 24'

agent-check:  ## ask the configured model provider ON the Pi, incl. one tool call
	ssh $(PI_HOST) 'cd $(PI_PATH) && .venv/bin/python -m edge.agent.check'

# Q travels over stdin, so quotes and umlauts need no escaping for the remote shell.
DB ?= events.db
export Q
ask-pi:  ## ask the agent ON the Pi, e.g. Q="What was seen today?" [DB=demo.db]
	@test -n "$$Q" || { echo 'usage: make ask-pi Q="What was seen today?" [DB=demo.db]' >&2; exit 2; }
	@printf '%s' "$$Q" | ssh $(PI_HOST) 'cd $(PI_PATH) && .venv/bin/python -m edge.agent.ask - --db $(DB)'

NOTE ?=
ARGS ?=
eval-pi:  ## evaluate the agent ON the Pi (minutes, a few cents), report to docs/evaluation/ [NOTE="..." ARGS="--only ID --repeat 5"]
	ssh -o ServerAliveInterval=30 $(PI_HOST) 'cd $(PI_PATH) && .venv/bin/python -m edge.agent.evaluation --out evaluation --note "$(NOTE)" $(ARGS)'
	mkdir -p docs/evaluation
	rsync -a --include='*.md' --include='*.json' --exclude='*' $(PI_HOST):$(PI_PATH)/evaluation/ docs/evaluation/

ssh:
	ssh $(PI_HOST)