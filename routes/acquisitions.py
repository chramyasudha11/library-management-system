from flask import Blueprint,g,jsonify,request
from database.db import get_db
from routes.auth import _json_error,role_required
acquisitions_bp=Blueprint("acquisitions",__name__,url_prefix="/api/acquisitions")

@acquisitions_bp.get("")
@role_required("Admin","Librarian")
def list_requests():
 rows=get_db().execute("SELECT a.*,u.full_name AS requester,rv.full_name AS reviewer FROM acquisition_requests a JOIN users u ON u.id=a.requested_by LEFT JOIN users rv ON rv.id=a.reviewed_by ORDER BY CASE a.status WHEN 'pending' THEN 0 ELSE 1 END,a.created_at DESC").fetchall()
 return jsonify({"requests":[dict(x) for x in rows]}),200

@acquisitions_bp.post("")
@role_required("Admin","Librarian")
def create_request():
 p=request.get_json(silent=True)
 if not isinstance(p,dict):return _json_error(400,"Bad Request","A JSON object is required.")
 title=p.get("title");author=p.get("author");qty=p.get("quantity");cost=p.get("estimated_cost",0)
 if not isinstance(title,str) or not title.strip() or not isinstance(author,str) or not author.strip():return _json_error(400,"Bad Request","title and author are required.")
 if isinstance(qty,bool) or not isinstance(qty,int) or not 1<=qty<=500:return _json_error(400,"Bad Request","quantity must be between 1 and 500.")
 if isinstance(cost,bool) or not isinstance(cost,(int,float)) or cost<0:return _json_error(400,"Bad Request","estimated_cost must be non-negative.")
 c=get_db();cur=c.execute("INSERT INTO acquisition_requests(requested_by,title,author,isbn,quantity,estimated_cost,supplier,notes) VALUES(?,?,?,?,?,?,?,?)",(g.current_user["id"],title.strip(),author.strip(),(p.get("isbn") or "").strip() or None,qty,float(cost),(p.get("supplier") or "").strip() or None,(p.get("notes") or "").strip() or None));c.commit()
 return jsonify({"message":"Acquisition request created.","request_id":cur.lastrowid}),201

@acquisitions_bp.patch("/<int:request_id>")
@role_required("Admin")
def review_request(request_id):
 p=request.get_json(silent=True)
 if not isinstance(p,dict) or p.get("status") not in ("approved","rejected","received"):return _json_error(400,"Bad Request","status must be approved, rejected, or received.")
 c=get_db();row=c.execute("SELECT status FROM acquisition_requests WHERE id=?",(request_id,)).fetchone()
 if not row:return _json_error(404,"Not Found","Acquisition request not found.")
 if row["status"] in ("rejected","received"):return _json_error(409,"Conflict","Finalized requests cannot be changed.")
 if p["status"]=="received" and row["status"]!="approved":return _json_error(409,"Conflict","Only approved requests can be marked received.")
 c.execute("UPDATE acquisition_requests SET status=?,reviewed_by=?,review_note=?,updated_at=CURRENT_TIMESTAMP WHERE id=?",(p["status"],g.current_user["id"],(p.get("review_note") or "").strip() or None,request_id));c.commit()
 return jsonify({"message":"Acquisition request updated."}),200
