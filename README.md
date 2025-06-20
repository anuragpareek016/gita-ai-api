# Gita AI API

This project exposes a FastAPI service that answers questions about the Bhagavad Gita using generative AI and classical commentaries.

## Prerequisites

- **Python 3.11** or higher
- A `GEMINI_API_KEY` environment variable with access to Google's Gemini models
- Optional `MAX_CONTEXT` environment variable to set how many slokas are sent to
  the AI (default: 20)
- Optional `ALLOWED_ORIGINS` environment variable to control allowed CORS
  origins (comma-separated, default: `*`)

## Installing dependencies

Create a virtual environment for Python 3.11 and install the requirements:

```bash
python3.11 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Set `GEMINI_API_KEY` in your shell or in a `.env` file so the application can authenticate with Gemini.  
The `.env` file is ignored by Docker images, so supply the key via environment variables when running the container.
You may also define `ALLOWED_ORIGINS` (comma-separated) to customize CORS behaviour.

## Running the API locally

Start the development server with `uvicorn`:

```bash
uvicorn app.main:app --reload --host 0.0.0.0 --port 8080
```

The API will be available at `http://localhost:8080`.

## Docker usage

Build the image and run it with your API key:

```bash
docker build -t gita-api .
docker run -e GEMINI_API_KEY=your-key \
           -e ALLOWED_ORIGINS="https://example.com" \
           -p 8080:8080 gita-api
```

The container launches `uvicorn` automatically and exposes port `8080`.

## Running tests

Install the additional requirements for development and run the test suite:

```bash
pip install -r requirements-dev.txt
pytest
```

## Cache and log files

During normal operation the API creates several cache files and a usage log
under `app/data`:

- `answer_cache.json`
- `question_cache.json`
- `hotspots.json` and `hotspots.json.lock`
- `api_usage.log`

These files are generated automatically. When deploying to a fresh
environment simply start the API and they will be created on demand. To reset
the caches, delete the files in `app/data` before launching the server.

## Running tests

Install the development requirements before running tests:

```bash
pip install -r requirements-dev.txt
```

Run the test suite with:

```bash
pytest
```
## License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.

