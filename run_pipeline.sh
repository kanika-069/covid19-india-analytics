#!/bin/zsh
# run_pipeline.sh - the whole project in one command (about a minute). Needs the Oracle container running.
set -e
cd "$(dirname "$0")"
PY=.venv/bin/python
$PY src/01_download_data.py "$@"      # add --offline to reuse the files already in data/raw
$PY src/02_clean_data.py
$PY src/alert_engine.py
$PY src/03_load_oracle.py
$PY src/04_analysis_charts.py
$PY src/05_export_powerbi.py
$PY tests/run_tests.py
$PY src/06_build_notebook.py
$PY src/07_build_web_dashboard.py
