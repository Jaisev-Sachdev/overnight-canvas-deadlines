#!/usr/bin/env bash
set -euo pipefail

echo "Setting up Canvas Deadline Monitor..."

# Check Python version
python3 --version

# Install dependencies
pip3 install -r requirements.txt --break-system-packages

# Create .env from example if missing
if [[ ! -f .env ]]; then
    cp .env.example .env
    echo "Created .env — please fill in your Canvas API token and Telegram credentials"
else
    echo ".env already exists"
fi

# Create logs dir
mkdir -p logs

echo "Setup complete! Run: python3 main.py"
