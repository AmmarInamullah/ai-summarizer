import os
import requests
from dotenv import load_dotenv

load_dotenv()

HF_API_KEY = os.getenv("HF_API_KEY")
if not HF_API_KEY:
    raise ValueError("HF_API_KEY not set in .env")

HEADERS = {"Authorization": f"Bearer {HF_API_KEY}", "Content-Type": "application/json"}

text = """
Urban transportation has become one of the most pressing challenges in modern cities. As populations continue to grow, traffic congestion has increased, leading to longer commuting times, higher fuel consumption, and more air pollution.
"""

API_URL = "https://api-inference.huggingface.co/models/facebook/bart-large-cnn"
payload = {"inputs": text}

try:
    response = requests.post(API_URL, headers=HEADERS, json=payload)
    response.raise_for_status()
    result = response.json()
    print("✅ Response from HF API:", result)
except Exception as e:
    print("❌ HF API call failed:", e)