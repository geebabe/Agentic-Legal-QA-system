"""API keys and model parameters."""

import os

# API keys
SERPER_API_KEY = os.getenv("SERPER_API_KEY", "")
COURTLISTENER_API_KEY = os.getenv("COURTLISTENER_API_KEY", "")
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")

# Model parameters
MODEL_NAME = os.getenv("L_MARS_MODEL", "gpt-4o-mini")
TEMPERATURE = float(os.getenv("L_MARS_TEMPERATURE", "0.0"))

# Paths
INPUTS_DIR = os.path.join(os.path.dirname(__file__), "data", "inputs")
BENCHMARKS_DIR = os.path.join(os.path.dirname(__file__), "data", "benchmarks")
