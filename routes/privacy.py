from flask import Blueprint,g,jsonify,request
from database.db import get_db
from routes.auth import _json_error,role_required
privacy_bp=Blueprint("privacy",__name__,url_prefix="/api/privacy")

@privacy_bp.get("/export")
@role_required("Member")
def export_member_data():
 c=get_db();uid=g.current_user["id"]
 user=c.execute("SELECT id,full_name,email,role,is_active,created_at,updated_at FROM users WHERE id=?",(uid,)).fetchone()
 borrows=c.execute("SELECT br.id,b.isbn,b.title,b.author,br.borrowed_at,br.due_date,br.returned_at,br.status FROM borrow_records br JOIN books b ON b.id=br.book_id WHERE br.user_id=? ORDER BY br.id",(uid,)).fetchall()
 reservations=c.execute("SELECT r.id,b.isbn,b.title,r.status,r.reserved_at,r.expires_at,r.fulfilled_at FROM reservations r JOIN books b ON b.id=r.book_id WHERE r.user_id=? ORDER BY r.id",(uid,)).fetchall()
 fines=c.execute("SELECT id,borrow_record_id,days_overdue,amount,status,notes,assessed_at,resolved_at FROM fines WHERE user_id=? ORDER BY id",(uid,)).fetchall()
 notifications=c.execute("SELECT id,title,message,category,is_read,created_at FROM notifications WHERE user_id=? ORDER BY id",(uid,)).fetchall()
 requests=c.execute("SELECT id,request_type,details,status,staff_note,created_at,updated_at FROM privacy_requests WHERE user_id=? ORDER BY id",(uid,)).fetchall()
 return jsonify({"export_version":1,"profile":dict(user) if user else None,"borrowing_history":[dict(x) for x in borrows],"reservations":[dict(x) for x in reservations],"fines":[dict(x) for x in fines],"notifications":[dict(x) for x in notifications],"privacy_requests":[dict(x) for x in requests]}),200

@privacy_bp.post("/requests")
@role_required("Member")
def create_privacy_request():
 p=request.get_json(silent=True)
 if not isinstance(p,dict) or p.get("request_type") not in ("account_closure","data_correction"):return _json_error(400,"Bad Request","request_type must be account_closure or data_correction.")
 details=p.get("details","")
 if not isinstance(details,str) or len(details)>2000:return _json_error(400,"Bad Request","details must be text no longer than 2000 characters.")
 c=get_db();pending=c.execute("SELECT id FROM privacy_requests WHERE user_id=? AND request_type=? AND status IN ('submitted','under_review')",(g.current_user["id"],p["request_type"])).fetchone()
 if pending:return _json_error(409,"Conflict","A request of this type is already pending.")
 cur=c.execute("INSERT INTO privacy_requests(user_id,request_type,details) VALUES(?,?,?)",(g.current_user["id"],p["request_type"],details.strip() or None));c.commit()
 return jsonify({"request_id":cur.lastrowid,"message":"Privacy request submitted."}),201

@privacy_bp.get("/requests")
@role_required("Member","Admin","Librarian")
def list_privacy_requests():
 c=get_db();staff=g.current_user["role"] in ("Admin","Librarian")
 rows=c.execute("SELECT p.id,p.user_id,p.request_type,p.details,p.status,p.staff_note,p.created_at,p.updated_at,u.full_name AS member_name FROM privacy_requests p JOIN users u ON u.id=p.user_id"+("" if staff else " WHERE p.user_id=?")+" ORDER BY p.created_at DESC",() if staff else (g.current_user["id"],)).fetchall()
 return jsonify({"requests":[dict(x) for x in rows]}),200

@privacy_bp.patch("/requests/<int:request_id>")
@role_required("Admin")
def review_privacy_request(request_id):
 p=request.get_json(silent=True)
 if not isinstance(p,dict) or p.get("status") not in ("under_review","completed","rejected"):return _json_error(400,"Bad Request","A valid review status is required.")
 note=p.get("staff_note","")
 if not isinstance(note,str) or len(note)>2000:return _json_error(400,"Bad Request","staff_note is too long.")
 c=get_db();cur=c.execute("UPDATE privacy_requests SET status=?,reviewed_by=?,staff_note=?,updated_at=CURRENT_TIMESTAMP WHERE id=?",(p["status"],g.current_user["id"],note.strip() or None,request_id));c.commit()
 if not cur.rowcount:return _json_error(404,"Not Found","Privacy request not found.")
 return jsonify({"message":"Privacy request reviewed."}),200
