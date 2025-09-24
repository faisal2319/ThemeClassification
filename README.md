# Task2 - Classification API

A FastAPI-based classification system with Celery workers for processing posts using OpenAI's API and machine learning models.

## Prerequisites

- Docker and Docker Compose installed
- OpenAI API key

## Setup Instructions

1. **Clone and navigate to the project directory:**
   ```bash
   cd /path/to/task2/backend
   ```

2. **Add your OpenAI API key:**
   Open `docker-compose.yml` and replace the empty `OPENAI_API_KEY=` values with your actual API key:
   ```yaml
   environment:
     - OPENAI_API_KEY=your_openai_api_key_here
   ```

   You need to update this in both the `fastapi` and `celery` services.

3. **Start the services:**
   ```bash
   docker-compose up --build
   ```

4. **Access the API:**
   Once all services are running, you can access:
   - FastAPI documentation: http://localhost:8000/docs
   - API endpoints: http://localhost:8000

## Project Structure

```
backend/
├── database/           # Database models and session management
├── server/            # FastAPI application and routes
├── workers/           # Celery worker for background tasks
├── sample_posts.json  # Sample data for testing
├── docker-compose.yml # Docker compose configuration
├── Dockerfile.fastapi # FastAPI service Dockerfile
├── Dockerfile.celery  # Celery worker Dockerfile
└── requirements.txt   # Python dependencies
```

## Sample Data

The project includes sample posts data in `backend/sample_posts.json` that you can use for testing the classification endpoints. This file contains various posts in Arabic related to different categories like:

- Real estate financing
- Personal loans
- Credit cards
- Education
- Fashion and shopping
- Technology products

## API Usage

1. Navigate to http://localhost:8000/docs to access the interactive API documentation
2. Use the provided endpoints to classify posts using the sample data
3. The API supports both synchronous and asynchronous processing through Celery workers

## Services

The project consists of four main services:
- **FastAPI**: Main API server
- **Celery**: Background task worker for classification
- **Redis**: Message broker and result backend
- **PostgreSQL**: Database for storing classification results

## Stopping the Services

To stop all running services:
```bash
docker-compose down
```

To stop and remove volumes:
```bash
docker-compose down -v
```