"""Start the local Flask development server for the MCS app."""

import os

from dotenv import load_dotenv

load_dotenv()

from app import create_app


app = create_app()


if __name__ == "__main__":
    debug = os.getenv("FLASK_DEBUG", "true").lower() in {"1", "true", "yes", "on"}
    port = int(os.getenv("PORT", "5001"))
    app.run(debug=debug, port=port)
