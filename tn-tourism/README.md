# AI-Driven Adaptive Tourism Intelligence (Team Elevate)

Prototype for Tamil Nadu hill stations: **React (Vite) frontend + FastAPI backend**.
Destination recommendations use the sample data in `backend/data.py` unless MongoDB is configured. Recommendation scoring remains rule-based.

## Features (8)
Recommendation · Crowd forecast + what-if · Low-crowd alternatives · Eco impact · Route optimizer (Dijkstra) ·
Day-wise itinerary · Destination comparison · Budget planner

## Run it (two terminals)

### 1. Backend (Python 3.10+)
```
cd backend
python -m venv venv
venv\Scripts\activate          # Windows   (Mac/Linux: source venv/bin/activate)
pip install -r requirements.txt
uvicorn main:app --reload
```
API docs: http://127.0.0.1:8000/docs

Optional backend services are configured with environment variables:
```
MONGODB_URI=mongodb://localhost:27017
MONGODB_DATABASE=terratrip
ADMIN_USERNAME=admin
ADMIN_PASSWORD=<at-least-12-characters>
ADMIN_TOKEN_SECRET=<at-least-32-random-characters>
```
MongoDB stores admin accounts, managed destinations and saved trips. The weather endpoint uses Open-Meteo and does not require an API key.

Set `VITE_GOOGLE_MAPS_API_KEY` in `frontend/.env` for the Maps JavaScript API. It is a public browser key, not a server secret: restrict it by website HTTP referrer and enable only the Google Maps JavaScript, Geocoding, and Directions APIs. The root `.gitignore` excludes `.env` files. Without a valid key, the Maps view provides Google Maps search links instead of an embedded map.

New APIs:
- `POST /api/recommendations/group` accepts `travel_type`, `travellers`, `budget`, `days`, `travel_date`, and optional per-traveller `members` preferences.
- `GET /api/weather?destination=ooty&date=YYYY-MM-DD` returns weather and activity/rain advice for supported destinations.
- `POST /api/admin/login` returns an admin bearer token. Use it with `Authorization: Bearer <token>` for destination CRUD at `/api/admin/destinations`, attraction CRUD at `/api/admin/destinations/{id}/attractions`, and crowd/food/hotel/tourism updates at `/api/admin/destinations/{id}/tourism`.
- `POST /api/trips` saves an itinerary and returns a trip ID plus anonymous access token. Send the token as `X-Trip-Access-Token` to `GET /api/trips/{id}` or `GET /api/trips/{id}/pdf`.
- `POST /api/food/recommendations` returns preference-aware foods, approximate prices, budget tiers, and verified nearby OpenStreetMap restaurant listings.
- `GET /api/safety?destination=ooty&date=YYYY-MM-DD` returns weather-linked alerts, emergency numbers, and safety instructions.
- `POST /api/reviews` stores a submitted destination or restaurant review; `GET /api/reviews/summary` returns destination/restaurant sentiment percentages and feedback themes. Sentiment is lexicon-based, with negation and emphasis handling; it does not use a trained model or generated reviews.
- `POST /api/trips/simulate` compares an original and modified plan without saving or overwriting either plan.
- `POST /api/accessibility/recommendations` filters destinations by wheelchair, parking, restroom, or route requirements. Unverified facilities remain explicitly unknown.

The Maps & routes view reads `VITE_GOOGLE_MAPS_API_KEY` from the frontend environment, geocodes the existing destination and attraction names through Google Maps, displays returned locations, and requests driving directions between selected destinations. The existing schematic route optimizer remains available and is not replaced.

### Crowd-model data status

The project includes a provenance-gated scikit-learn training pipeline and a rule-based prediction fallback. No verified destination/date-level dataset or trained model is bundled, so model training and metrics remain pending. See [backend/CROWD_DATA.md](backend/CROWD_DATA.md) for the official-source investigation, destination coverage status, exact CSV/manifest format, validation steps, and training procedure. Do not populate the pipeline with synthetic visitor counts.

### 2. Frontend (Node 18+)
```
cd frontend
npm install
npm run dev
```
Open http://localhost:5173

## Folder structure
```
tn-tourism/
├── backend/   main.py (API routes) · logic.py (crowd, eco, Dijkstra, itinerary) · data.py (sample data)
└── frontend/  src/App.jsx (all screens) · src/api.js · src/styles.css · vite.config.js (proxies /api to backend)
```
