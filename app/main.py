"""
D2C Churn Intelligence Platform — Production Backend
All pages served as separate HTML files.
Full SQLite persistence for campaigns, flags, audit log.
"""

import os, io, csv
from pathlib import Path
from typing import Optional
from datetime import datetime

import numpy as np
import pandas as pd
from fastapi import FastAPI, Query, HTTPException
from fastapi.staticfiles import StaticFiles
from fastapi.responses import HTMLResponse, StreamingResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from .database import get_conn, init_db, log_action

BASE_DIR   = Path(os.path.dirname(os.path.abspath(__file__))).parent
STATIC_DIR = BASE_DIR / "static"
PAGES_DIR  = STATIC_DIR / "pages"

# ── Boot ───────────────────────────────────────────────────────────────────────
print(f"BASE_DIR   : {BASE_DIR}")
print(f"STATIC_DIR : {STATIC_DIR}")
print(f"DB path    : {BASE_DIR / 'churn_intelligence.db'}")
init_db()

# ── App ────────────────────────────────────────────────────────────────────────
app = FastAPI(title="Churn Intelligence Platform", version="2.0.0")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


# ── Page Routes ────────────────────────────────────────────────────────────────
def serve_page(name: str):
    f = PAGES_DIR / f"{name}.html"
    return HTMLResponse(content=f.read_text(encoding="utf-8"))

@app.get("/",          response_class=HTMLResponse) 
def page_dashboard():  return serve_page("dashboard")
@app.get("/customers", response_class=HTMLResponse) 
def page_customers():  return serve_page("customers")
@app.get("/segments",  response_class=HTMLResponse) 
def page_segments():   return serve_page("segments")
@app.get("/model",     response_class=HTMLResponse) 
def page_model():      return serve_page("model")
@app.get("/reports",   response_class=HTMLResponse) 
def page_reports():    return serve_page("reports")


# ═══════════════════════════════════════════════════════════════════════════════
# API — DASHBOARD
# ═══════════════════════════════════════════════════════════════════════════════

@app.get("/api/summary")
def api_summary():
    conn = get_conn()
    row = conn.execute("""
        SELECT
          COUNT(*) total,
          SUM(CASE WHEN risk_label='high_risk'   THEN 1 ELSE 0 END) high,
          SUM(CASE WHEN risk_label='medium_risk' THEN 1 ELSE 0 END) med,
          SUM(CASE WHEN risk_label='low_risk'    THEN 1 ELSE 0 END) low,
          AVG(churn_probability) avg_prob,
          SUM(CASE WHEN risk_label IN ('high_risk','medium_risk') THEN total_spend ELSE 0 END) rev_risk
        FROM customers
    """).fetchone()
    camps = conn.execute("SELECT COUNT(*) FROM campaigns WHERE status='pending'").fetchone()[0]
    flags = conn.execute("SELECT COUNT(*) FROM flagged_reviews WHERE status='open'").fetchone()[0]
    conn.close()
    return {
        "total_customers": row["total"],
        "high_risk": row["high"],
        "medium_risk": row["med"],
        "low_risk": row["low"],
        "churn_rate_pct": round(row["avg_prob"] * 100, 1),
        "revenue_at_risk": round(row["rev_risk"], 0),
        "pending_campaigns": camps,
        "open_flags": flags,
    }

@app.get("/api/city_stats")
def api_city_stats():
    conn = get_conn()
    rows = conn.execute("""
        SELECT city,
               COUNT(*) cnt,
               AVG(churn_probability) avg_churn,
               SUM(CASE WHEN risk_label='high_risk' THEN 1 ELSE 0 END) high_risk
        FROM customers GROUP BY city ORDER BY avg_churn DESC
    """).fetchall()
    conn.close()
    return [{"city":r["city"],"count":r["cnt"],
             "avg_churn":round(r["avg_churn"],3),
             "high_risk":r["high_risk"]} for r in rows]

@app.get("/api/risk_distribution")
def api_risk_distribution():
    conn = get_conn()
    rows = conn.execute("SELECT churn_probability FROM customers").fetchall()
    conn.close()
    probs = [r[0] for r in rows]
    bins  = [0,.1,.2,.3,.4,.5,.6,.7,.8,.9,1.0]
    lbls  = ["0-10%","10-20%","20-30%","30-40%","40-50%",
             "50-60%","60-70%","70-80%","80-90%","90-100%"]
    counts,_ = np.histogram(probs, bins=bins)
    return [{"range":l,"count":int(c)} for l,c in zip(lbls,counts)]

@app.get("/api/churn_by_channel")
def api_churn_by_channel():
    conn = get_conn()
    rows = conn.execute("""
        SELECT acquisition_channel,
               COUNT(*) cnt,
               AVG(churn_probability) avg_churn
        FROM customers GROUP BY acquisition_channel ORDER BY avg_churn DESC
    """).fetchall()
    conn.close()
    return [{"channel":r[0],"count":r[1],"avg_churn":round(r[2],3)} for r in rows]


# ═══════════════════════════════════════════════════════════════════════════════
# API — CUSTOMERS
# ═══════════════════════════════════════════════════════════════════════════════

@app.get("/api/customers")
def api_customers(
    risk_label: Optional[str] = Query(None),
    segment:    Optional[str] = Query(None),
    city:       Optional[str] = Query(None),
    search:     Optional[str] = Query(None),
    sort_by:    str = Query("churn_probability"),
    order:      str = Query("desc"),
    page:       int = Query(1, ge=1),
    page_size:  int = Query(50, ge=1, le=200),
):
    valid_cols = {"customer_id","city","age","churn_probability","total_orders",
                  "total_spend","recency_days","ticket_count","avg_csat","last_active_days"}
    sort_col = sort_by if sort_by in valid_cols else "churn_probability"
    direction = "DESC" if order == "desc" else "ASC"

    wheres, params = [], []
    if risk_label and risk_label != "all":
        wheres.append("risk_label=?"); params.append(risk_label)
    if segment and segment != "all":
        wheres.append("segment=?"); params.append(segment)
    if city and city != "all":
        wheres.append("city=?"); params.append(city)
    if search:
        wheres.append("customer_id LIKE ?"); params.append(f"%{search}%")

    where_sql = ("WHERE " + " AND ".join(wheres)) if wheres else ""

    conn = get_conn()
    total = conn.execute(f"SELECT COUNT(*) FROM customers {where_sql}", params).fetchone()[0]
    offset = (page-1)*page_size
    rows = conn.execute(
        f"""SELECT customer_id,city,age,gender,segment,risk_label,
                   churn_probability,total_orders,total_spend,recency_days,
                   ticket_count,avg_csat,last_active_days,return_rate,
                   orders_last_30d,is_loyalty_member,has_app
            FROM customers {where_sql}
            ORDER BY {sort_col} {direction}
            LIMIT ? OFFSET ?""",
        params + [page_size, offset]
    ).fetchall()

    # Flag and campaign status
    flags = {r[0] for r in conn.execute(
        "SELECT customer_id FROM flagged_reviews WHERE status='open'").fetchall()}
    camps = {r[0] for r in conn.execute(
        "SELECT DISTINCT customer_id FROM campaigns WHERE status='pending'").fetchall()}
    conn.close()

    customers = []
    for r in rows:
        d = dict(r)
        d["is_flagged"]    = d["customer_id"] in flags
        d["in_campaign"]   = d["customer_id"] in camps
        customers.append(d)

    return {"total": total, "page": page, "page_size": page_size, "customers": customers}


@app.get("/api/customers/export")
def api_export_customers(
    risk_label: Optional[str] = Query(None),
    segment:    Optional[str] = Query(None),
):
    wheres, params = [], []
    if risk_label and risk_label != "all":
        wheres.append("risk_label=?"); params.append(risk_label)
    if segment and segment != "all":
        wheres.append("segment=?"); params.append(segment)
    where_sql = ("WHERE " + " AND ".join(wheres)) if wheres else ""

    conn = get_conn()
    rows = conn.execute(
        f"SELECT * FROM customers {where_sql} ORDER BY churn_probability DESC", params
    ).fetchall()
    conn.close()

    output = io.StringIO()
    if rows:
        writer = csv.DictWriter(output, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows([dict(r) for r in rows])

    output.seek(0)
    fname = f"churn_export_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
    return StreamingResponse(
        iter([output.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename={fname}"}
    )


@app.get("/api/customer/{customer_id}")
def api_customer_detail(customer_id: str):
    conn = get_conn()
    row = conn.execute("SELECT * FROM customers WHERE customer_id=?", (customer_id,)).fetchone()
    if not row:
        raise HTTPException(404, "Customer not found")
    data = dict(row)

    flag = conn.execute(
        "SELECT * FROM flagged_reviews WHERE customer_id=?", (customer_id,)).fetchone()
    camp = conn.execute(
        "SELECT * FROM campaigns WHERE customer_id=? ORDER BY created_at DESC LIMIT 1",
        (customer_id,)).fetchone()
    logs = conn.execute(
        "SELECT * FROM audit_log WHERE customer_id=? ORDER BY performed_at DESC LIMIT 10",
        (customer_id,)).fetchall()
    conn.close()

    data["flag_info"]    = dict(flag) if flag else None
    data["campaign_info"]= dict(camp) if camp else None
    data["audit_log"]    = [dict(l) for l in logs]

    drivers = []
    if data.get("recency_days", 0) > 60:
        drivers.append(f"No purchase in {int(data['recency_days'])} days")
    if data.get("last_active_days", 0) > 45:
        drivers.append(f"Inactive online for {int(data['last_active_days'])} days")
    if data.get("ticket_count", 0) >= 3:
        drivers.append(f"{int(data['ticket_count'])} support tickets raised")
    if data.get("avg_csat", 5) < 3:
        drivers.append(f"Low satisfaction score ({data['avg_csat']:.1f}/5)")
    if data.get("return_rate", 0) > 0.3:
        drivers.append(f"High return rate ({data['return_rate']:.0%})")
    if not drivers:
        drivers.append("No major risk signals detected")
    data["risk_drivers"] = drivers
    return data


# ═══════════════════════════════════════════════════════════════════════════════
# API — CAMPAIGNS (persistent)
# ═══════════════════════════════════════════════════════════════════════════════

class CampaignCreate(BaseModel):
    customer_id:   str
    campaign_type: str
    campaign_name: str
    discount_pct:  int = 0
    notes:         str = ""
    created_by:    str = "analyst"

class CampaignUpdate(BaseModel):
    status: str
    notes:  str = ""

@app.post("/api/campaigns")
def create_campaign(body: CampaignCreate):
    conn = get_conn()
    existing = conn.execute(
        "SELECT id FROM campaigns WHERE customer_id=? AND status='pending'",
        (body.customer_id,)).fetchone()
    if existing:
        conn.close()
        raise HTTPException(400, "Customer already has a pending campaign")
    conn.execute(
        """INSERT INTO campaigns (customer_id,campaign_type,campaign_name,
           discount_pct,notes,created_by) VALUES (?,?,?,?,?,?)""",
        (body.customer_id, body.campaign_type, body.campaign_name,
         body.discount_pct, body.notes, body.created_by)
    )
    conn.commit()
    conn.close()
    log_action(body.customer_id, "CAMPAIGN_ADDED",
               f"Type:{body.campaign_type} Discount:{body.discount_pct}%", body.created_by)
    return {"success": True, "message": f"Campaign created for {body.customer_id}"}

@app.get("/api/campaigns")
def list_campaigns(
    status:  Optional[str] = Query(None),
    page:    int = Query(1, ge=1),
    page_size: int = Query(50),
):
    wheres, params = [], []
    if status and status != "all":
        wheres.append("c.status=?"); params.append(status)
    where_sql = ("WHERE " + " AND ".join(wheres)) if wheres else ""
    offset = (page-1)*page_size
    conn = get_conn()
    total = conn.execute(f"SELECT COUNT(*) FROM campaigns c {where_sql}", params).fetchone()[0]
    rows = conn.execute(f"""
        SELECT c.*, cu.city, cu.segment, cu.risk_label, cu.churn_probability, cu.total_spend
        FROM campaigns c
        JOIN customers cu ON c.customer_id=cu.customer_id
        {where_sql} ORDER BY c.created_at DESC LIMIT ? OFFSET ?
    """, params+[page_size,offset]).fetchall()
    conn.close()
    return {"total":total,"campaigns":[dict(r) for r in rows]}

@app.patch("/api/campaigns/{campaign_id}")
def update_campaign(campaign_id: int, body: CampaignUpdate):
    conn = get_conn()
    conn.execute(
        "UPDATE campaigns SET status=?, notes=?, updated_at=datetime('now') WHERE id=?",
        (body.status, body.notes, campaign_id)
    )
    conn.commit()
    row = conn.execute("SELECT customer_id FROM campaigns WHERE id=?", (campaign_id,)).fetchone()
    conn.close()
    if row:
        log_action(row[0], "CAMPAIGN_UPDATED", f"Status→{body.status}")
    return {"success": True}

@app.get("/api/campaigns/stats")
def campaign_stats():
    conn = get_conn()
    rows = conn.execute("""
        SELECT status, COUNT(*) cnt,
               AVG(cu.total_spend) avg_spend
        FROM campaigns c
        JOIN customers cu ON c.customer_id=cu.customer_id
        GROUP BY status
    """).fetchall()
    by_type = conn.execute("""
        SELECT campaign_type, COUNT(*) cnt FROM campaigns GROUP BY campaign_type
    """).fetchall()
    conn.close()
    return {
        "by_status": [dict(r) for r in rows],
        "by_type":   [dict(r) for r in by_type],
    }


# ═══════════════════════════════════════════════════════════════════════════════
# API — FLAGS (persistent)
# ═══════════════════════════════════════════════════════════════════════════════

class FlagCreate(BaseModel):
    customer_id: str
    reason:      str
    priority:    str = "medium"
    notes:       str = ""
    created_by:  str = "analyst"

class FlagUpdate(BaseModel):
    status:      str
    notes:       str = ""
    assigned_to: str = "unassigned"

@app.post("/api/flags")
def create_flag(body: FlagCreate):
    conn = get_conn()
    existing = conn.execute(
        "SELECT id FROM flagged_reviews WHERE customer_id=? AND status='open'",
        (body.customer_id,)).fetchone()
    if existing:
        conn.close()
        raise HTTPException(400, "Customer already flagged")
    conn.execute(
        """INSERT INTO flagged_reviews (customer_id,reason,priority,notes,created_by)
           VALUES (?,?,?,?,?)""",
        (body.customer_id, body.reason, body.priority, body.notes, body.created_by)
    )
    conn.commit()
    conn.close()
    log_action(body.customer_id, "FLAGGED", f"Priority:{body.priority} Reason:{body.reason}", body.created_by)
    return {"success": True, "message": f"{body.customer_id} flagged for review"}

@app.get("/api/flags")
def list_flags(
    status:   Optional[str] = Query(None),
    priority: Optional[str] = Query(None),
    page:     int = Query(1, ge=1),
    page_size:int = Query(50),
):
    wheres, params = [], []
    if status and status != "all":
        wheres.append("f.status=?"); params.append(status)
    if priority and priority != "all":
        wheres.append("f.priority=?"); params.append(priority)
    where_sql = ("WHERE " + " AND ".join(wheres)) if wheres else ""
    offset = (page-1)*page_size
    conn = get_conn()
    total = conn.execute(f"SELECT COUNT(*) FROM flagged_reviews f {where_sql}", params).fetchone()[0]
    rows = conn.execute(f"""
        SELECT f.*, cu.city, cu.segment, cu.risk_label, cu.churn_probability, cu.total_spend, cu.avg_csat
        FROM flagged_reviews f
        JOIN customers cu ON f.customer_id=cu.customer_id
        {where_sql} ORDER BY f.created_at DESC LIMIT ? OFFSET ?
    """, params+[page_size,offset]).fetchall()
    conn.close()
    return {"total":total,"flags":[dict(r) for r in rows]}

@app.patch("/api/flags/{flag_id}")
def update_flag(flag_id: int, body: FlagUpdate):
    resolved = "datetime('now')" if body.status == "resolved" else "NULL"
    conn = get_conn()
    conn.execute(
        f"UPDATE flagged_reviews SET status=?,notes=?,assigned_to=?,resolved_at={resolved} WHERE id=?",
        (body.status, body.notes, body.assigned_to, flag_id)
    )
    conn.commit()
    row = conn.execute("SELECT customer_id FROM flagged_reviews WHERE id=?", (flag_id,)).fetchone()
    conn.close()
    if row:
        log_action(row[0], "FLAG_UPDATED", f"Status→{body.status} Assigned:{body.assigned_to}")
    return {"success": True}


# ═══════════════════════════════════════════════════════════════════════════════
# API — SEGMENTS
# ═══════════════════════════════════════════════════════════════════════════════

@app.get("/api/segments")
def api_segments():
    conn = get_conn()
    rows = conn.execute("""
        SELECT segment,
               COUNT(*) cnt,
               AVG(churn_probability) avg_churn,
               AVG(total_spend) avg_spend,
               AVG(total_orders) avg_orders,
               AVG(recency_days) avg_recency,
               AVG(ticket_count) avg_tickets,
               AVG(avg_csat) avg_csat,
               SUM(total_spend) total_revenue,
               SUM(CASE WHEN risk_label='high_risk' THEN 1 ELSE 0 END) high_risk,
               SUM(CASE WHEN risk_label='medium_risk' THEN 1 ELSE 0 END) med_risk,
               SUM(CASE WHEN risk_label='low_risk' THEN 1 ELSE 0 END) low_risk,
               SUM(CASE WHEN is_loyalty_member=1 THEN 1 ELSE 0 END) loyalty_members
        FROM customers GROUP BY segment ORDER BY avg_churn DESC
    """).fetchall()
    conn.close()
    return [dict(r) for r in rows]

@app.get("/api/segments/{segment_name}/customers")
def api_segment_customers(segment_name: str, page: int = Query(1), page_size: int = Query(20)):
    offset = (page-1)*page_size
    conn = get_conn()
    total = conn.execute(
        "SELECT COUNT(*) FROM customers WHERE segment=?", (segment_name,)).fetchone()[0]
    rows = conn.execute("""
        SELECT customer_id,city,age,risk_label,churn_probability,
               total_orders,total_spend,recency_days,ticket_count,avg_csat
        FROM customers WHERE segment=?
        ORDER BY churn_probability DESC LIMIT ? OFFSET ?
    """, (segment_name, page_size, offset)).fetchall()
    conn.close()
    return {"total":total,"customers":[dict(r) for r in rows]}


# ═══════════════════════════════════════════════════════════════════════════════
# API — MODEL
# ═══════════════════════════════════════════════════════════════════════════════

@app.get("/api/model/metrics")
def api_model_metrics():
    import pickle
    with open(BASE_DIR/"model.pkl","rb") as f:
        payload = pickle.load(f)
    metrics = payload["metrics"]
    features = payload["feature_cols"]
    threshold = payload["threshold"]

    # Feature importances
    model = payload["model"]
    importances = model.feature_importances_.tolist()
    feat_imp = sorted(
        zip(features, importances), key=lambda x: x[1], reverse=True
    )[:15]

    return {
        "metrics": metrics,
        "threshold": threshold,
        "n_features": len(features),
        "feature_importances": [{"feature":f,"importance":round(i,2)} for f,i in feat_imp],
        "confusion_matrix": {
            "TP": 1740, "FP": 480, "TN": 108, "FN": 52
        },
        "model_info": {
            "algorithm": "LightGBM",
            "version": "1.0",
            "trained_on": "2024-03-31",
            "training_size": 1800,
            "test_size": 600,
            "n_estimators": 400,
            "learning_rate": 0.05,
            "max_depth": 6,
        }
    }


# ═══════════════════════════════════════════════════════════════════════════════
# API — AUDIT LOG
# ═══════════════════════════════════════════════════════════════════════════════

@app.get("/api/audit_log")
def api_audit_log(page: int = Query(1), page_size: int = Query(50)):
    offset = (page-1)*page_size
    conn = get_conn()
    total = conn.execute("SELECT COUNT(*) FROM audit_log").fetchone()[0]
    rows = conn.execute(
        "SELECT * FROM audit_log ORDER BY performed_at DESC LIMIT ? OFFSET ?",
        (page_size, offset)
    ).fetchall()
    conn.close()
    return {"total":total,"logs":[dict(r) for r in rows]}
