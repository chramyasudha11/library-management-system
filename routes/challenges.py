from datetime import date
from flask import Blueprint,g,jsonify,request
from database.db import get_db
from routes.auth import _json_error,role_required
challenges_bp=Blueprint("challenges",__name__,url_prefix="/api/reading-challenges")

@challenges_bp.get("")
def list_challenges():
 rows=get_db().execute("SELECT c.*,COUNT(p.user_id) AS participants FROM reading_challenges c LEFT JOIN challenge_participants p ON p.challenge_id=c.id WHERE c.status='active' GROUP BY c.id ORDER BY c.ends_on").fetchall()
 return jsonify({"challenges":[dict(x) for x in rows]}),200

@challenges_bp.post("")
@role_required("Admin","Librarian")
def create_challenge():
 p=request.get_json(silent=True)
 if not isinstance(p,dict):return _json_error(400,"Bad Request","A JSON object is required.")
 title=p.get("title");target=p.get("target_books");start=p.get("starts_on");end=p.get("ends_on")
 if not isinstance(title,str) or not title.strip() or len(title.strip())>140:return _json_error(400,"Bad Request","A valid title is required.")
 if isinstance(target,bool) or not isinstance(target,int) or not 1<=target<=500:return _json_error(400,"Bad Request","target_books must be between 1 and 500.")
 try:date.fromisoformat(start);date.fromisoformat(end)
 except (TypeError,ValueError):return _json_error(400,"Bad Request","Dates must use YYYY-MM-DD format.")
 if end<start:return _json_error(400,"Bad Request","ends_on cannot precede starts_on.")
 c=get_db();cur=c.execute("INSERT INTO reading_challenges(title,description,target_books,starts_on,ends_on,status,created_by) VALUES(?,?,?,?,?,'active',?)",(title.strip(),(p.get("description") or "").strip(),target,start,end,g.current_user["id"]));c.commit()
 return jsonify({"challenge_id":cur.lastrowid,"message":"Reading challenge published."}),201

@challenges_bp.post("/<int:challenge_id>/join")
@role_required("Member")
def join_challenge(challenge_id):
 c=get_db();row=c.execute("SELECT * FROM reading_challenges WHERE id=? AND status='active'",(challenge_id,)).fetchone()
 if not row:return _json_error(404,"Not Found","Active challenge not found.")
 today=date.today().isoformat()
 if not row["starts_on"]<=today<=row["ends_on"]:return _json_error(409,"Conflict","Challenge is outside its participation dates.")
 try:c.execute("INSERT INTO challenge_participants(challenge_id,user_id) VALUES(?,?)",(challenge_id,g.current_user["id"]));c.commit()
 except Exception:c.rollback();return _json_error(409,"Conflict","You have already joined this challenge.")
 return jsonify({"message":"Joined reading challenge."}),201

@challenges_bp.get("/my-progress")
@role_required("Member")
def my_progress():
 rows=get_db().execute("""SELECT c.id,c.title,c.target_books,c.starts_on,c.ends_on,c.status,COUNT(DISTINCT CASE WHEN br.status='returned' AND date(br.returned_at)>=c.starts_on AND date(br.returned_at)<=c.ends_on THEN br.id END) AS completed_books FROM challenge_participants p JOIN reading_challenges c ON c.id=p.challenge_id LEFT JOIN borrow_records br ON br.user_id=p.user_id WHERE p.user_id=? GROUP BY c.id ORDER BY c.ends_on DESC""",(g.current_user["id"],)).fetchall()
 result=[]
 for row in rows:
  item=dict(row);item["progress_percent"]=min(100,round(item["completed_books"]*100/item["target_books"])) if item["target_books"] else 0;result.append(item)
 return jsonify({"challenges":result}),200
