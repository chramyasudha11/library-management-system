from flask import Blueprint, g, jsonify, request
from database.db import get_db
from routes.auth import _json_error, role_required

events_bp = Blueprint("events", __name__, url_prefix="/api/events")

@events_bp.get("")
def list_events():
 conn=get_db(); rows=conn.execute("""SELECT e.*, COUNT(CASE WHEN r.status='registered' THEN 1 END) AS registrations FROM library_events e LEFT JOIN event_registrations r ON r.event_id=e.id GROUP BY e.id ORDER BY e.starts_at""").fetchall()
 return jsonify({"events":[dict(x) for x in rows]}),200

@events_bp.post("")
@role_required("Admin","Librarian")
def create_event():
 p=request.get_json(silent=True)
 if not isinstance(p,dict): return _json_error(400,"Bad Request","A JSON object is required.")
 title=p.get("title"); starts=p.get("starts_at"); capacity=p.get("capacity")
 if not isinstance(title,str) or not title.strip() or len(title.strip())>160: return _json_error(400,"Bad Request","title is required and must be at most 160 characters.")
 if not isinstance(starts,str) or not starts.strip(): return _json_error(400,"Bad Request","starts_at is required.")
 if isinstance(capacity,bool) or not isinstance(capacity,int) or capacity<1: return _json_error(400,"Bad Request","capacity must be a positive integer.")
 c=get_db(); cur=c.execute("INSERT INTO library_events(title,description,starts_at,capacity,created_by) VALUES(?,?,?,?,?)",(title.strip(),(p.get("description") or "").strip(),starts.strip(),capacity,g.current_user["id"])); c.commit()
 return jsonify({"message":"Event created.","event_id":cur.lastrowid}),201

@events_bp.post("/<int:event_id>/register")
@role_required("Member")
def register_event(event_id):
 c=get_db(); c.execute("BEGIN IMMEDIATE"); e=c.execute("SELECT * FROM library_events WHERE id=?",(event_id,)).fetchone()
 if e is None: c.rollback(); return _json_error(404,"Not Found","Event not found.")
 if e["status"]!="scheduled": c.rollback(); return _json_error(409,"Conflict","Event is not open for registration.")
 existing=c.execute("SELECT status FROM event_registrations WHERE event_id=? AND user_id=?",(event_id,g.current_user["id"])).fetchone()
 if existing and existing["status"]=="registered": c.rollback(); return _json_error(409,"Conflict","You are already registered.")
 count=c.execute("SELECT COUNT(*) FROM event_registrations WHERE event_id=? AND status='registered'",(event_id,)).fetchone()[0]
 if count>=e["capacity"]: c.rollback(); return _json_error(409,"Conflict","Event capacity has been reached.")
 if existing: c.execute("UPDATE event_registrations SET status='registered',registered_at=CURRENT_TIMESTAMP WHERE event_id=? AND user_id=?",(event_id,g.current_user["id"]))
 else: c.execute("INSERT INTO event_registrations(event_id,user_id) VALUES(?,?)",(event_id,g.current_user["id"]))
 c.commit(); return jsonify({"message":"Registration confirmed."}),201

@events_bp.delete("/<int:event_id>/registration")
@role_required("Member")
def cancel_registration(event_id):
 c=get_db(); cur=c.execute("UPDATE event_registrations SET status='cancelled' WHERE event_id=? AND user_id=? AND status='registered'",(event_id,g.current_user["id"])); c.commit()
 if not cur.rowcount: return _json_error(404,"Not Found","Active registration not found.")
 return jsonify({"message":"Registration cancelled."}),200

@events_bp.get("/my-registrations")
@role_required("Member")
def my_registrations():
 rows=get_db().execute("SELECT e.id,e.title,e.starts_at,e.status,r.registered_at,r.status AS registration_status FROM event_registrations r JOIN library_events e ON e.id=r.event_id WHERE r.user_id=? ORDER BY e.starts_at DESC",(g.current_user["id"],)).fetchall()
 return jsonify({"registrations":[dict(x) for x in rows]}),200
