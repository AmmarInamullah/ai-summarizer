
import os
from flask import Flask, request, jsonify, render_template
from flask_cors import CORS
from pymongo import MongoClient
from dotenv import load_dotenv
from datetime import datetime, timezone
import requests

load_dotenv()

app = Flask(__name__)
CORS(app)

HF_API_KEY = os.getenv("HF_API_KEY")
MONGODB_URI = os.getenv("MONGODB_URI")

# MongoDB connection
collection = None
if MONGODB_URI:
    try:
        client = MongoClient(MONGODB_URI)
        db = client['ai_summarizer']
        collection = db['history']
        print("✅ MongoDB connected")
    except Exception as e:
        print(f"⚠️ MongoDB connection failed: {e}")
else:
    print("⚠️ No MongoDB URI found")

def summarize_with_hf(text):
    if not HF_API_KEY:
        return "Error: HF_API_KEY not set. Please add your HuggingFace API key to .env file"
    
    # CORRECT URL - using router endpoint
    API_URL = "https://router.huggingface.co/hf-inference/models/google/pegasus-xsum"
    headers = {"Authorization": f"Bearer {HF_API_KEY}"}
    
    try:
        print(f"Calling HuggingFace API with text length: {len(text)}")
        response = requests.post(API_URL, headers=headers, json={"inputs": text}, timeout=60)
        
        if response.status_code == 200:
            result = response.json()
            if isinstance(result, list) and len(result) > 0:
                summary = result[0].get("summary_text", str(result))
            else:
                summary = str(result)
            print(f"✅ Summary generated: {summary[:50]}...")
            return summary
        else:
            error_msg = f"API Error {response.status_code}: {response.text[:200]}"
            print(f"❌ {error_msg}")
            return error_msg
    except requests.exceptions.Timeout:
        return "Error: API request timed out (text may be too long)"
    except Exception as e:
        return f"Error: {str(e)}"

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/api/summarize', methods=['POST'])
def summarize():
    data = request.get_json()
    text = data.get('text', '').strip()
    
    if len(text) < 50:
        return jsonify({"error": "Text too short. Please enter at least 50 characters."}), 400
    
    # Get summary from HuggingFace
    summary = summarize_with_hf(text)
    
    # Save to MongoDB if available (FIXED: use collection is not None)
    if collection is not None:
        try:
            # Check if text already exists
            existing = collection.find_one({"text": text[:200]})
            if not existing:
                collection.insert_one({
                    "text": text[:200],  # Store first 200 chars only
                    "summary": summary,
                    "created_at": datetime.now(timezone.utc)
                })
                print("✅ Saved to MongoDB")
        except Exception as e:
            print(f"⚠️ Failed to save to MongoDB: {e}")
    
    return jsonify({"summary": summary})

@app.route('/api/history', methods=['GET'])
def history():
    if collection is None:
        return jsonify([])
    
    history_items = []
    try:
        for doc in collection.find().sort("created_at", -1).limit(10):
            history_items.append({
                "text": doc.get("text", ""),
                "summary": doc.get("summary", "")
            })
    except Exception as e:
        print(f"⚠️ Error fetching history: {e}")
    
    return jsonify(history_items)

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(debug=False, host='0.0.0.0', port=port)