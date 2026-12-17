#!/bin/sh
pip install -r requirements.txt
python3 -m uvicorn app.main:app --port 8000
