# AI Systems: Gita Vector API Architecture

[![Language: Python](https://img.shields.io/badge/Language-Python%203.11-3776AB?logo=python&style=flat-square)]()
[![Architecture: LLM](https://img.shields.io/badge/Architecture-RAG_Vector_Search-0052CC?style=flat-square)]()
[![Deployment: Docker](https://img.shields.io/badge/Deployment-Docker-2496ED?logo=docker&style=flat-square)]()
[![Maintenance: Archived/Educational](https://img.shields.io/badge/Maintenance-Educational-blue.svg?style=flat-square)]()

## Overview
This repository houses the backend execution engine for the "Gita AI" application. Designed as a strict RESTful API, it implements a Retrieval-Augmented Generation (RAG) architecture, utilizing high-dimensional vector embeddings to perform semantic search across sacred philosophical texts, returning highly contextualized payloads to the frontend client.

## Problem Statement
Standard relational databases (SQL) and keyword-based search engines (Elasticsearch) fail to capture the semantic *meaning* of user queries. If a user asks "How do I overcome grief?", a standard database will only look for the literal string "grief". This repository solves that architectural limitation by implementing a Vector Database index. It converts both the source literature and the user's queries into mathematical vectors, computing the Cosine Similarity to return philosophical passages that contextually answer the query, regardless of the exact vocabulary used.

## Key Features
- **Vector Embedding Pipeline:** Programmatically converts raw text into floating-point arrays utilizing advanced Large Language Model (LLM) embedding APIs.
- **Semantic Search Engine:** Replaces standard SQL `WHERE` clauses with mathematical K-Nearest Neighbors (KNN) algorithms to rank contextual relevance.
- **Decoupled REST API:** Operates entirely independent of the frontend UI, allowing for multi-platform integration (Web, iOS, Android) via standard JSON HTTP responses.
- **Containerized Deployment:** A `Dockerfile` is provided for running the API in a container, and an `app.yaml` (App Engine-style) config is included. No live deployment is claimed here; verify the current hosting setup before relying on it.

## Architecture

```mermaid
graph TD
    User[Frontend Client] -->|HTTP POST /query| API[FastAPI Engine]
    API -->|Encode Query| Embedding[LLM Embedding Service]
    
    Embedding -->|Generate Vector Data| VectorDB[(Vector Database)]
    VectorDB -->|Calculate Cosine Similarity| API
    
    API -->|Return JSON Payload| User
```

## Technology Stack
- **Language:** Python 3.11
- **API Framework:** FastAPI (Uvicorn)
- **Containerization:** Docker
- **Deployment Config:** Docker (`Dockerfile`) and `app.yaml` are included in the repo; no live cloud deployment is verified in this README.
- **Testing:** `pytest` (Abstract Syntax Tree Validation)
- **Documentation:** GitHub Flavored Markdown (GFM)

## Project Structure
```text
gita-ai-api/
├── app/                     # Core API routing and LLM logic
├── create_index.py          # ETL script to generate initial Vector Embeddings
├── Dockerfile               # Containerization blueprint
├── app.yaml                 # App Engine-style deployment config
├── requirements.txt         # Python dependency orchestration
├── tests/                   # Automated Pytest CI verification
└── README.md                # System documentation
```

## Installation
Ensure Python 3 and Docker are installed locally. Note: Copy `.env.example` to `.env` and provide your own `GEMINI_API_KEY` and Firebase credentials via environment variables.
```bash
git clone https://github.com/anuragpareek016/gita-ai-api.git
cd gita-ai-api
cp .env.example .env
pip install -r requirements.txt
```

## Usage
Run this backend via Docker locally:
```bash
docker build -t gita-ai-api .
docker run -p 8080:8080 --env-file .env gita-ai-api
```

## Examples
*Conceptual mathematical logic for Vector Search Retrieval:*
```python
# The backend converts both the source text and the query into vectors
# It then calculates the mathematical distance between them
def calculate_cosine_similarity(vec_a, vec_b):
    dot_product = sum(a*b for a, b in zip(vec_a, vec_b))
    magnitude = math.sqrt(sum(a**2 for a in vec_a)) * math.sqrt(sum(b**2 for b in vec_b))
    return dot_product / magnitude
```

## Screenshots
> [!NOTE]
> *API backend architectures do not possess native GUIs. Interaction occurs via cURL or Postman.*

## Visual Demonstrations
> [!NOTE]
> *HTTP execution telemetry and JSON routing are output directly to the Docker daemon console.*

## Testing
We utilize a dynamic Pytest wrapper to recursively scan the repository, generating Abstract Syntax Trees (AST) for all `.py` routing files. This guarantees that zero syntax errors exist within the backend infrastructure, preventing the Docker container from crashing during its `CMD` boot sequence.
```bash
pytest tests/
```

## Performance Notes
- **API Latency:** Not benchmarked. No measured latency figure is claimed; response time depends on local embedding/search work and the external Gemini API call, and should be measured in the actual deployment environment before quoting a number.

## Future Improvements
- **Latency Benchmarking:** Add a repeatable benchmark (cold start, cache hit, cache miss) before making any performance claim. Semantic search already uses a local `sentence-transformers` model; answer generation calls the Gemini API.

## Contributing
This repository is primarily for personal reference and academic archival.

## License
Licensed under the MIT License.
