"""Entry point. `python app.py` runs a local server; hosting platforms import `app`."""
import os

from summarizer import create_app

app = create_app()

if __name__ == '__main__':
    port = int(os.environ.get('PORT', 5000))
    app.run(host='127.0.0.1', port=port, debug=False)
