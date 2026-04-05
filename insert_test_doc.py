from pymongo import MongoClient
from datetime import datetime, timezone

# Correct URI format
MONGO_URI = "mongodb+srv://ammarinamullah2019_db_user:TBXHwXRJ6rhsCHgW@cluster0.btrf5kf.mongodb.net/ai_summarizer?retryWrites=true&w=majority"

client = MongoClient(MONGO_URI)
db = client['ai_summarizer']
collection = db['history']

test_doc = {
    "text": "Artificial Intelligence is transforming technology by enabling machines to learn from data.",
    "summary": "AI helps machines learn from data to improve technology.",
    "created_at": datetime.now(timezone.utc)  # timezone-aware
}

# Insert the test document
insert_result = collection.insert_one(test_doc)
print("Inserted document ID:", insert_result.inserted_id)