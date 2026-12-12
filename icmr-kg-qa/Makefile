PY ?= python
export PYTHONPATH := src

install:        ; pip install -r requirements.txt
catalog:        ; $(PY) -m stwkg.cli catalog --live
download:       ; $(PY) -m stwkg.cli download
build:          ; $(PY) -m stwkg.cli build
build-llm:      ; $(PY) -m stwkg.cli build --llm
build-neo4j:    ; $(PY) -m stwkg.cli build --backend neo4j --wipe
stats:          ; $(PY) -m stwkg.cli stats --min-nodes 14000
all: catalog download build stats          ## full real-corpus build (local graph file)
fixtures:       ; $(PY) -m stwkg.cli fixtures
test:           ; $(PY) -m pytest -q tests
eval-fixture:   fixtures ; $(PY) eval/run_eval.py --set fixture
eval:           ; $(PY) eval/run_eval.py --set routing
api:            ; uvicorn stwkg.api.main:app --reload --port 8000
ui:             ; streamlit run src/stwkg/ui/app.py
ask:            ; $(PY) -m stwkg.cli ask "$(Q)"
scale-test:     ; $(PY) scripts/scale_test.py 90
