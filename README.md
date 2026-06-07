# VeriVote-AI

Real-Time Multi-Identity Verification & Anti-Spoofing Authentication System

## Overview

VeriVote-AI is a highly secure, edge-optimized multi-identity verification platform engineered to prevent structural identification fraud, presentation attacks, and double-voting manipulation. The platform integrates:

- Computer vision preprocessing (OpenCV)
- Deep-learning texture validation (MobileNetV3)
- Spatial depth estimation (MiDaS INT8)
- 512-dimensional biometric embedding (ArcFace)

Runs entirely on commodity CPU-bound hardware with no cloud dependency.

## Tech Stack

- **Frontend**: React.js, TailwindCSS, WebRTC, WebSocket, Web Audio API
- **Backend**: FastAPI (Python 3.11+), OpenCV, EasyOCR, ONNXRuntime, pgvector
- **Databases**: PostgreSQL (primary), MongoDB (telemetry), SQLite (local offline cache)
- **Containerization**: Docker + Docker Compose

## Prerequisites

- Docker & Docker Compose
- Python 3.11+
- Node.js 18+
- PostgreSQL 15+ with pgvector extension
- MongoDB 6+

## Quick Start

### Using Docker Compose (Recommended)

```bash
git clone https://github.com/your-org/verivote-ai.git
cd verivote-ai
cp backend/.env.example backend/.env
cp frontend/.env.development frontend/.env.local
docker-compose up --build
```

Frontend: http://localhost:3000  
Backend API: http://localhost:8000  
API Docs: http://localhost:8000/docs

### Manual Setup

#### Backend

```bash
cd backend
python -m venv venv
source venv/bin/activate  # Windows: venv\Scripts\activate
pip install -r requirements.txt

# Download ONNX models (place in backend/app/models/)
# - specialized_mobilenet.onnx
# - midas_small_int8.onnx
# - arcface_512d.onnx

uvicorn main:app --host 0.0.0.0 --port 8000 --reload
```

#### Frontend

```bash
cd frontend
npm install
npm start
```

## Environment Variables

### Backend (`backend/.env`)

```
DATABASE_URL=postgresql://user:password@localhost:5432/verivote
MONGODB_URL=mongodb://localhost:27017/verivote_telemetry
SECRET_KEY=your-256-bit-secret-key
JWT_ALGORITHM=HS256
ACCESS_TOKEN_EXPIRE_MINUTES=480
REDIS_URL=redis://localhost:6379
ENVIRONMENT=development
LOG_LEVEL=INFO
MAX_WORKERS=4
LIVENESS_THRESHOLD=50
FACE_MATCH_THRESHOLD=0.65
```

### Frontend (`frontend/.env.development`)

```
REACT_APP_API_URL=http://localhost:8000
REACT_APP_WS_URL=ws://localhost:8000/ws
REACT_APP_ENV=development
```

## Architecture

```
WebRTC Camera → useWebSocket hook → FastAPI WebSocket
                                        ↓
                              vision_prep.py (OpenCV)
                                        ↓
                              liveness_pad.py (MiDaS + MobileNetV3)
                                        ↓
                              ocr_engine.py (EasyOCR)
                                        ↓
                              recognition.py (ArcFace 512D)
                                        ↓
                              election_mgr.py (Atomic DB)
                                        ↓
                              WebSocket Response → StatusDisplay
```

## Running Tests

```bash
cd backend
pytest tests/ -v --cov=app
```

## Performance Targets

| Metric | Target |
|--------|--------|
| False Acceptance Rate (FAR) | ≤ 0.001% |
| Spoof Acceptance Rate (SAR) | ≤ 0.5% |
| End-to-End Latency | ≤ 2.5s |
| Duplicate Vote Block Rate | 100% |

## Security

- RBAC enforcement with JWT tokens
- PII scrubbing engine (Zero-Disclosure layer)
- ACID transactions for vote state changes
- Offline SQLite cache with secure merge on reconnect

## License

Strictly Confidential — Engineering & Stakeholder Review Only
