from datetime import datetime
from flask import Blueprint,g,jsonify,request
from database.db import get_db
from routes.auth import _json_error,role_required
rooms_bp=Blueprint("rooms",__name__,url_prefix="/api/rooms")

def _parse_slot(p):
 try:
  start=datetime.fromisoformat(p.get("starts_at","").replace("Z","+00:00"));end=datetime.fromisoformat(p.get("ends_at","").replace("Z","+00:00"))
 except (TypeError,ValueError):return None,None
 if end<=start or (end-start).total_seconds()>4*3600:return None,None
 return start,end

@rooms_bp.get("")
def list_rooms():
 rows=get_db().execute("SELECT r.*,COUNT(CASE WHEN b.status='confirmed' AND b.ends_at>CURRENT_TIMESTAMP THEN 1 END) AS upcoming_bookings FROM library_rooms r LEFT JOIN room_bookings b ON b.room_id=r.id WHERE r.is_active=1 GROUP BY r.id ORDER BY r.name").fetchall()
 return jsonify({"rooms":[dict(x) for x in rows]}),200

@rooms_bp.post("")
@role_required("Admin","Librarian")
def create_room():
 p=request.get_json(silent=True)
 if not isinstance(p,dict):return _json_error(400,"Bad Request","A JSON object is required.")
 name=p.get("name");capacity=p.get("capacity")
 if not isinstance(name,str) or not name.strip() or len(name.strip())>100:return _json_error(400,"Bad Request","Room name is required.")
 if isinstance(capacity,bool) or not isinstance(capacity,int) or not 1<=capacity<=200:return _json_error(400,"Bad Request","capacity must be between 1 and 200.")
 c=get_db()
 try:cur=c.execute("INSERT INTO library_rooms(name,location,capacity,equipment) VALUES(?,?,?,?)",(name.strip(),(p.get("location") or "").strip(),capacity,(p.get("equipment") or "").strip()));c.commit()
 except Exception:c.rollback();return _json_error(409,"Conflict","Room name already exists.")
 return jsonify({"room_id":cur.lastrowid,"message":"Room created."}),201

@rooms_bp.post("/<int:room_id>/bookings")
@role_required("Member")
def create_booking(room_id):
 p=request.get_json(silent=True)
 if not isinstance(p,dict):return _json_error(400,"Bad Request","A JSON object is required.")
 start,end=_parse_slot(p)
 if start is None:return _json_error(400,"Bad Request","Provide a valid future time slot of at most four hours.")
 if start.tzinfo is None or end.tzinfo is None:return _json_error(400,"Bad Request","Timestamps must include a timezone.")
 if start<=datetime.now(start.tzinfo):return _json_error(400,"Bad Request","Bookings must start in the future.")
 purpose=p.get("purpose")
 if not isinstance(purpose,str) or not purpose.strip() or len(purpose.strip())>250:return _json_error(400,"Bad Request","purpose is required and must be at most 250 characters.")
 c=get_db();c.execute("BEGIN IMMEDIATE")
 room=c.execute("SELECT id FROM library_rooms WHERE id=? AND is_active=1",(room_id,)).fetchone()
 if not room:c.rollback();return _json_error(404,"Not Found","Active room not found.")
 conflict=c.execute("SELECT 1 FROM room_bookings WHERE room_id=? AND status='confirmed' AND starts_at < ? AND ends_at > ? LIMIT 1",(room_id,end.isoformat(),start.isoformat())).fetchone()
 if conflict:c.rollback();return _json_error(409,"Conflict","The room is already booked for an overlapping time.")
 cur=c.execute("INSERT INTO room_bookings(room_id,user_id,starts_at,ends_at,purpose) VALUES(?,?,?,?,?)",(room_id,g.current_user["id"],start.isoformat(),end.isoformat(),purpose.strip()));c.commit()
 return jsonify({"booking_id":cur.lastrowid,"message":"Room booked."}),201

@rooms_bp.get("/my-bookings")
@role_required("Member")
def my_bookings():
 rows=get_db().execute("SELECT b.id,b.room_id,r.name AS room_name,b.starts_at,b.ends_at,b.purpose,b.status FROM room_bookings b JOIN library_rooms r ON r.id=b.room_id WHERE b.user_id=? ORDER BY b.starts_at DESC",(g.current_user["id"],)).fetchall()
 return jsonify({"bookings":[dict(x) for x in rows]}),200

@rooms_bp.delete("/bookings/<int:booking_id>")
@role_required("Admin","Librarian","Member")
def cancel_booking(booking_id):
 c=get_db();row=c.execute("SELECT user_id,status,starts_at FROM room_bookings WHERE id=?",(booking_id,)).fetchone()
 if not row:return _json_error(404,"Not Found","Booking not found.")
 if g.current_user["role"]=="Member" and row["user_id"]!=g.current_user["id"]:return _json_error(403,"Forbidden","You can cancel only your own booking.")
 if row["status"]!="confirmed" or row["starts_at"]<=datetime.now().isoformat():return _json_error(409,"Conflict","This booking can no longer be cancelled.")
 c.execute("UPDATE room_bookings SET status='cancelled' WHERE id=?",(booking_id,));c.commit();return jsonify({"message":"Booking cancelled."}),200
