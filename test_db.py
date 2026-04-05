from dotenv import load_dotenv
import os
from pymongo import MongoClient

load_dotenv()  # <-- load .env file

MONGODB_URI = os.getenv("MONGODB_URI")
client = MongoClient(MONGODB_URI)

try:
    client.admin.command("ping")
    print("✅ MongoDB connected!")
except Exception as e:
    print("❌ Error:", e)