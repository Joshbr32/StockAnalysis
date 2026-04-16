#!/bin/bash
set -e

echo "Initializing database..."
python scripts/setup_db.py

echo "Starting FastAPI server..."
uvicorn trading.api.main:app --host 0.0.0.0 --port 8000 &

echo "Starting Streamlit UI..."
streamlit run src/trading/ui/app.py --server.port 8501 --server.address 0.0.0.0 --server.headless true

wait
