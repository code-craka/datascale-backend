#!/bin/bash

# Unset conflicting environment variables
unset DATABASE_URL

# Start the FastAPI server
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
