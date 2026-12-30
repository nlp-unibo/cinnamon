#!/bin/bash
set -euo pipefail

sphinx-build -b html -W --keep-going source build/html
