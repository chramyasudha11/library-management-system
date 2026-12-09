from urllib.parse import urlparse
from flask import Blueprint,g,jsonify,request
from database.db import get_db
from routes.auth import _json_error,role_required
digital_bp=Blueprint("digital_resources",__name__,url_prefix="/api/digital-resources")
TYPES=("ebook","journal","research_paper","audio","video","reference","other")

def _valid_url(value):
 if not isinstance(value,str) or len(value)>2048:return False
 parsed=urlparse(value.strip())
 return parsed.scheme in ("https","http") and bool(parsed.netloc)

@digital_bp.get("")
def list_resources():
 kind=request.args.get("type")
 if kind and kind not in TYPES:return _json_error(400,"Bad Request","Invalid resource type filter.")
 sql="SELECT d.id,d.title,d.creator,d.resource_type,d.description,d.access_url,c.name AS category FROM digital_resources d LEFT JOIN categories c ON c.id=d.category_id WHERE d.is_active=1"
 params=[]
 if kind:sql+=" AND d.resource_type=?";params.append(kind)
 q=(request.args.get("q") or "").strip()
 if q:sql+=" AND (d.title LIKE ? OR d.creator LIKE ? OR d.description LIKE ?)";params.extend([f"%{q}%"]*3)
 sql+=" ORDER BY LOWER(d.title) LIMIT 100"
 rows=get_db().execute(sql,params).fetchall();return jsonify({"resources":[dict(x) for x in rows],"total":len(rows)}),200

@digital_bp.post("")
@role_required("Admin","Librarian")
def create_resource():
 p=request.get_json(silent=True)
 if not isinstance(p,dict):return _json_error(400,"Bad Request","A JSON object is required.")
 title=p.get("title");kind=p.get("resource_type");url=p.get("access_url");category=p.get("category_id")
 if not isinstance(title,str) or not title.strip() or len(title.strip())>200:return _json_error(400,"Bad Request","title is required and limited to 200 characters.")
 if kind not in TYPES:return _json_error(400,"Bad Request","Invalid resource_type.")
 if not _valid_url(url):return _json_error(400,"Bad Request","access_url must be a valid HTTP or HTTPS URL.")
 if category is not None and (isinstance(category,bool) or not isinstance(category,int) or not get_db().execute("SELECT 1 FROM categories WHERE id=?",(category,)).fetchone()):return _json_error(400,"Bad Request","category_id must identify an existing category.")
 c=get_db();cur=c.execute("INSERT INTO digital_resources(title,creator,resource_type,description,access_url,category_id,created_by) VALUES(?,?,?,?,?,?,?)",(title.strip(),(p.get("creator") or "").strip() or None,kind,(p.get("description") or "").strip() or None,url.strip(),category,g.current_user["id"]));c.commit()
 return jsonify({"resource_id":cur.lastrowid,"message":"Digital resource added."}),201

@digital_bp.get("/<int:resource_id>")
def access_resource(resource_id):
 c=get_db();row=c.execute("SELECT id,title,creator,resource_type,description,access_url,category_id FROM digital_resources WHERE id=? AND is_active=1",(resource_id,)).fetchone()
 if not row:return _json_error(404,"Not Found","Digital resource not found.")
 if g.get("current_user") is not None:
  c.execute("INSERT INTO digital_resource_access(resource_id,user_id) VALUES(?,?)",(resource_id,g.current_user["id"]));c.commit()
 return jsonify({"resource":dict(row)}),200

@digital_bp.patch("/<int:resource_id>/status")
@role_required("Admin","Librarian")
def set_resource_status(resource_id):
 p=request.get_json(silent=True);active=p.get("is_active") if isinstance(p,dict) else None
 if not isinstance(active,bool):return _json_error(400,"Bad Request","is_active must be a boolean.")
 c=get_db();cur=c.execute("UPDATE digital_resources SET is_active=?,updated_at=CURRENT_TIMESTAMP WHERE id=?",(int(active),resource_id));c.commit()
 if not cur.rowcount:return _json_error(404,"Not Found","Digital resource not found.")
 return jsonify({"message":"Digital resource status updated."}),200

@digital_bp.get("/<int:resource_id>/usage")
@role_required("Admin","Librarian")
def resource_usage(resource_id):
 c=get_db();row=c.execute("SELECT id,title FROM digital_resources WHERE id=?",(resource_id,)).fetchone()
 if not row:return _json_error(404,"Not Found","Digital resource not found.")
 summary=c.execute("SELECT COUNT(*) AS total_accesses,COUNT(DISTINCT user_id) AS unique_members,MAX(accessed_at) AS last_accessed FROM digital_resource_access WHERE resource_id=?",(resource_id,)).fetchone()
 return jsonify({"resource":dict(row),"usage":dict(summary)}),200
