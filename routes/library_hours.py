from datetime import date,datetime
from flask import Blueprint,g,jsonify,request
from database.db import get_db
from routes.auth import _json_error,role_required
hours_bp=Blueprint("library_hours",__name__,url_prefix="/api/library-hours")

def _time_valid(value):
 try:datetime.strptime(value,"%H:%M");return True
 except (TypeError,ValueError):return False

@hours_bp.get("")
def get_hours():
 c=get_db();weekly=c.execute("SELECT weekday,opens_at,closes_at,is_closed FROM library_hours ORDER BY weekday").fetchall();closures=c.execute("SELECT closure_date,title,reason FROM library_closures WHERE closure_date>=? ORDER BY closure_date LIMIT 100",(date.today().isoformat(),)).fetchall()
 return jsonify({"weekly_hours":[dict(x) for x in weekly],"upcoming_closures":[dict(x) for x in closures]}),200

@hours_bp.put("/<int:weekday>")
@role_required("Admin")
def set_day_hours(weekday):
 if weekday not in range(7):return _json_error(400,"Bad Request","weekday must be 0 (Monday) through 6 (Sunday).")
 p=request.get_json(silent=True)
 if not isinstance(p,dict) or not isinstance(p.get("is_closed"),bool):return _json_error(400,"Bad Request","is_closed boolean is required.")
 closed=p["is_closed"];opens=p.get("opens_at");closes=p.get("closes_at")
 if closed:opens=closes=None
 elif not (_time_valid(opens) and _time_valid(closes) and closes>opens):return _json_error(400,"Bad Request","Provide valid 24-hour opening and closing times with closing after opening.")
 c=get_db();c.execute("INSERT INTO library_hours(weekday,opens_at,closes_at,is_closed,updated_by) VALUES(?,?,?,?,?) ON CONFLICT(weekday) DO UPDATE SET opens_at=excluded.opens_at,closes_at=excluded.closes_at,is_closed=excluded.is_closed,updated_by=excluded.updated_by,updated_at=CURRENT_TIMESTAMP",(weekday,opens,closes,int(closed),g.current_user["id"]));c.commit()
 return jsonify({"message":"Opening hours updated."}),200

@hours_bp.post("/closures")
@role_required("Admin")
def add_closure():
 p=request.get_json(silent=True)
 if not isinstance(p,dict):return _json_error(400,"Bad Request","A JSON object is required.")
 day=p.get("closure_date");title=p.get("title")
 try:date.fromisoformat(day)
 except (TypeError,ValueError):return _json_error(400,"Bad Request","closure_date must use YYYY-MM-DD format.")
 if not isinstance(title,str) or not title.strip() or len(title.strip())>120:return _json_error(400,"Bad Request","A closure title is required and limited to 120 characters.")
 c=get_db()
 try:cur=c.execute("INSERT INTO library_closures(closure_date,title,reason,created_by) VALUES(?,?,?,?)",(day,title.strip(),(p.get("reason") or "").strip() or None,g.current_user["id"]));c.commit()
 except Exception:c.rollback();return _json_error(409,"Conflict","A closure already exists for this date.")
 return jsonify({"closure_id":cur.lastrowid,"message":"Closure added."}),201

@hours_bp.delete("/closures/<int:closure_id>")
@role_required("Admin")
def remove_closure(closure_id):
 c=get_db();cur=c.execute("DELETE FROM library_closures WHERE id=?",(closure_id,));c.commit()
 if not cur.rowcount:return _json_error(404,"Not Found","Closure not found.")
 return jsonify({"message":"Closure removed."}),200

@hours_bp.get("/status/<day>")
def day_status(day):
 try:chosen=date.fromisoformat(day)
 except ValueError:return _json_error(400,"Bad Request","Date must use YYYY-MM-DD format.")
 c=get_db();closure=c.execute("SELECT title,reason FROM library_closures WHERE closure_date=?",(day,)).fetchone()
 if closure:return jsonify({"date":day,"is_open":False,"reason":dict(closure)}),200
 hours=c.execute("SELECT opens_at,closes_at,is_closed FROM library_hours WHERE weekday=?",(chosen.weekday(),)).fetchone()
 if not hours:return jsonify({"date":day,"is_open":None,"message":"Opening hours have not been configured."}),200
 return jsonify({"date":day,"is_open":not bool(hours["is_closed"]),"opens_at":hours["opens_at"],"closes_at":hours["closes_at"]}),200
