# D2C Churn Intelligence Platform v2.0

A production-ready customer churn monitoring platform with SQLite database, 5 fully functional pages, persistent campaign and flag management, CSV export, and audit logging.

## Tech Stack
- **Backend:** FastAPI (Python)
- **Database:** SQLite (file-based, zero setup)
- **Frontend:** Vanilla HTML/CSS/JS — no frameworks
- **Charts:** Chart.js
- **Model:** LightGBM (trained in Part 3)

## Pages
| Page | URL | Description |
|------|-----|-------------|
| Dashboard | `/` | KPIs, risk distribution, city chart, channel chart, segments overview |
| Customers | `/customers` | Full 3000-customer table, search, filter, sort, export CSV |
| Segments | `/segments` | RFM segment deep-dive with charts and drilldown |
| Model | `/model` | Feature importance, confusion matrix, metrics, responsible use |
| Reports | `/reports` | Campaign management, flagged reviews, audit log |

## Features
- ✅ SQLite database — all data persists across restarts
- ✅ Add customers to campaigns — saved to DB with type, discount, notes
- ✅ Flag customers for review — saved to DB with priority, reason, assignee
- ✅ Update campaign status — pending → sent → converted / cancelled
- ✅ Resolve flagged reviews — assign to team member, add notes
- ✅ Export customers to CSV — filterable by risk level and segment
- ✅ Full audit log — every action tracked with timestamp
- ✅ Pagination on all tables
- ✅ Sort and filter on customer table
- ✅ Customer detail modal with risk drivers and activity history

## How to Run

### 1. Install dependencies
```bash
pip install fastapi uvicorn pandas lightgbm scikit-learn pydantic
```

### 2. Start the server
```bash
uvicorn app.main:app --reload --port 8080
```

### 3. Open in browser
```
http://localhost:8080
```

The SQLite database (`churn_intelligence.db`) is created automatically on first run and imports all 3,000 scored customers.

## Deploy to Render

1. Push to GitHub
2. Go to render.com → New Web Service → Connect repo
3. Build command: `pip install fastapi uvicorn pandas lightgbm scikit-learn pydantic`
4. Start command: `uvicorn app.main:app --host 0.0.0.0 --port 10000`

## API Endpoints
| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/api/summary` | Dashboard KPIs |
| GET | `/api/customers` | Paginated customer list |
| GET | `/api/customers/export` | Download CSV |
| GET | `/api/customer/{id}` | Customer detail |
| GET | `/api/segments` | Segment stats |
| GET | `/api/model/metrics` | Model performance |
| POST | `/api/campaigns` | Create campaign |
| GET | `/api/campaigns` | List campaigns |
| PATCH | `/api/campaigns/{id}` | Update campaign |
| POST | `/api/flags` | Flag customer |
| GET | `/api/flags` | List flags |
| PATCH | `/api/flags/{id}` | Update flag |
| GET | `/api/audit_log` | Action history |
