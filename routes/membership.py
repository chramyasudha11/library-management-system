from datetime import date
from flask import Blueprint,g,jsonify,request
from database.db import get_db
from routes.auth import _json_error,role_required
membership_bp=Blueprint("membership",__name__,url_prefix="/api/memberships")

@membership_bp.get("/me")
@role_required("Member")
def my_membership():
 row=get_db().execute("SELECT membership_number,starts_on,expires_on,status,updated_at FROM memberships WHERE user_id=?",(g.current_user["id"],)).fetchone()
 if not row:return _json_error(404,"Not Found","Membership record has not been issued.")
 data=dict(row)
 if data["status"]=="active" and data["expires_on"]<date.today().isoformat():data["status"]="expired"
 return jsonify({"membership":data}),200

@membership_bp.get("")
@role_required("Admin","Librarian")
def list_memberships():
 rows=get_db().execute("SELECT m.*,u.full_name,u.email FROM memberships m JOIN users u ON u.id=m.user_id ORDER BY m.expires_on").fetchall()
 return jsonify({"memberships":[dict(x) for x in rows]}),200

@membership_bp.put("/<int:user_id>")
@role_required("Admin","Librarian")
def upsert_membership(user_id):
 p=request.get_json(silent=True)
 if not isinstance(p,dict):return _json_error(400,"Bad Request","A JSON object is required.")
 number=p.get("membership_number");starts=p.get("starts_on");expires=p.get("expires_on");status=p.get("status","active")
 if not all(isinstance(x,str) and x.strip() for x in (number,starts,expires)):return _json_error(400,"Bad Request","membership_number, starts_on and expires_on are required.")
 try:date.fromisoformat(starts);date.fromisoformat(expires)
 except ValueError:return _json_error(400,"Bad Request","Dates must use YYYY-MM-DD format.")
 if expires<starts:return _json_error(400,"Bad Request","expires_on cannot precede starts_on.")
 if status not in ("active","suspended","expired"):return _json_error(400,"Bad Request","Invalid membership status.")
 c=get_db()
 if not c.execute("SELECT 1 FROM users WHERE id=? AND role='Member'",(user_id,)).fetchone():return _json_error(404,"Not Found","Member not found.")
 try:c.execute("""INSERT INTO memberships(user_id,membership_number,starts_on,expires_on,status,updated_by) VALUES(?,?,?,?,?,?) ON CONFLICT(user_id) DO UPDATE SET membership_number=excluded.membership_number,starts_on=excluded.starts_on,expires_on=excluded.expires_on,status=excluded.status,updated_by=excluded.updated_by,updated_at=CURRENT_TIMESTAMP""",(user_id,number.strip(),starts,expires,status,g.current_user["id"]));c.commit()
 except Exception:c.rollback();return _json_error(409,"Conflict","Membership number is already assigned.")
 return jsonify({"message":"Membership saved."}),200
