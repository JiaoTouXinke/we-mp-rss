#!/bin/bash
export BROWSER_TYPE="${BROWSER_TYPE:-chromium}"
cd /app/
source install.sh
python3 main.py -job True -init True
