from flask import Blueprint,g,jsonify,request
from database.db import get_db
from routes.auth import _json_error,role_required
maintenance_bp=Blueprint("maintenance",__name__,url_prefix="/api/maintenance")

@maintenance_bp.post("")
@role_required("Admin","Librarian")
def report_issue():
 p=request.get_json(silent=True)
 if not isinstance(p,dict):return _json_error(400,"Bad Request","A JSON object is required.")
 book_id=p.get("book_id");kind=p.get("issue_type");desc=p.get("description");priority=p.get("priority","normal")
 if isinstance(book_id,bool) or not isinstance(book_id,int) or book_id<1:return _json_error(400,"Bad Request","book_id must be a positive integer.")
 if kind not in ("damaged","missing_pages","binding","barcode","other"):return _json_error(400,"Bad Request","Invalid issue_type.")
 if not isinstance(desc,str) or not desc.strip() or len(desc.strip())>2000:return _json_error(400,"Bad Request","description is required and limited to 2000 characters.")
 if priority not in ("low","normal","high","urgent"):return _json_error(400,"Bad Request","Invalid priority.")
 c=get_db()
 if not c.execute("SELECT 1 FROM books WHERE id=?",(book_id,)).fetchone():return _json_error(404,"Not Found","Book not found.")
 cur=c.execute("INSERT INTO book_maintenance(book_id,reported_by,issue_type,description,priority) VALUES(?,?,?,?,?)",(book_id,g.current_user["id"],kind,desc.strip(),priority));c.commit()
 return jsonify({"maintenance_id":cur.lastrowid,"message":"Maintenance issue recorded."}),201

@maintenance_bp.get("")
@role_required("Admin","Librarian")
def list_issues():
 status=request.args.get("status")
 if status and status not in ("reported","under_review","in_repair","resolved","rejected"):return _json_error(400,"Bad Request","Invalid status filter.")
 sql="SELECT m.*,b.title AS book_title,b.isbn,u.full_name AS reporter,a.full_name AS assignee FROM book_maintenance m JOIN books b ON b.id=m.book_id JOIN users u ON u.id=m.reported_by LEFT JOIN users a ON a.id=m.assigned_to"
 params=[]
 if status:sql+=" WHERE m.status=?";params.append(status)
 sql+=" ORDER BY CASE m.priority WHEN 'urgent' THEN 0 WHEN 'high' THEN 1 WHEN 'normal' THEN 2 ELSE 3 END,m.reported_at"
 rows=get_db().execute(sql,params).fetchall();return jsonify({"issues":[dict(x) for x in rows],"total":len(rows)}),200

@maintenance_bp.patch("/<int:issue_id>")
@role_required("Admin","Librarian")
def update_issue(issue_id):
 p=request.get_json(silent=True)
 if not isinstance(p,dict):return _json_error(400,"Bad Request","A JSON object is required.")
 status=p.get("status");assignee=p.get("assigned_to");note=p.get("resolution_note","")
 if status not in ("under_review","in_repair","resolved","rejected"):return _json_error(400,"Bad Request","Invalid maintenance status.")
 if assignee is not None and (isinstance(assignee,bool) or not isinstance(assignee,int) or not get_db().execute("SELECT 1 FROM users WHERE id=? AND role IN ('Admin','Librarian') AND is_active=1",(assignee,)).fetchone()):return _json_error(400,"Bad Request","assigned_to must identify an active staff account.")
 if not isinstance(note,str) or len(note)>2000:return _json_error(400,"Bad Request","resolution_note must be text no longer than 2000 characters.")
 c=get_db();row=c.execute("SELECT status FROM book_maintenance WHERE id=?",(issue_id,)).fetchone()
 if not row:return _json_error(404,"Not Found","Maintenance issue not found.")
 if row["status"] in ("resolved","rejected"):return _json_error(409,"Conflict","Finalized maintenance issues cannot be changed.")
 resolved="CURRENT_TIMESTAMP" if status in ("resolved","rejected") else "NULL"
 c.execute(f"UPDATE book_maintenance SET status=?,assigned_to=COALESCE(?,assigned_to),resolution_note=?,resolved_at={resolved} WHERE id=?",(status,assignee,note.strip() or None,issue_id));c.commit()
 return jsonify({"message":"Maintenance issue updated."}),200
