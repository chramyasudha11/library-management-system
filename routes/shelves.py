from flask import Blueprint,g,jsonify,request
from database.db import get_db
from routes.auth import _json_error,role_required
shelves_bp=Blueprint("shelves",__name__,url_prefix="/api/shelves")

@shelves_bp.get("")
def list_shelves():
 rows=get_db().execute("SELECT s.*,COUNT(a.book_id) AS assigned_titles FROM library_shelves s LEFT JOIN book_shelf_assignments a ON a.shelf_id=s.id GROUP BY s.id ORDER BY s.shelf_code").fetchall()
 return jsonify({"shelves":[dict(x) for x in rows]}),200

@shelves_bp.post("")
@role_required("Admin","Librarian")
def create_shelf():
 p=request.get_json(silent=True)
 if not isinstance(p,dict):return _json_error(400,"Bad Request","A JSON object is required.")
 code=p.get("shelf_code");capacity=p.get("capacity",100)
 if not isinstance(code,str) or not code.strip() or len(code.strip())>40:return _json_error(400,"Bad Request","shelf_code is required and limited to 40 characters.")
 if isinstance(capacity,bool) or not isinstance(capacity,int) or not 1<=capacity<=10000:return _json_error(400,"Bad Request","capacity must be between 1 and 10000.")
 c=get_db()
 try:cur=c.execute("INSERT INTO library_shelves(shelf_code,room,floor,section,capacity) VALUES(?,?,?,?,?)",(code.strip(),(p.get("room") or "").strip(),(p.get("floor") or "").strip(),(p.get("section") or "").strip(),capacity));c.commit()
 except Exception:c.rollback();return _json_error(409,"Conflict","Shelf code already exists.")
 return jsonify({"shelf_id":cur.lastrowid,"message":"Shelf created."}),201

@shelves_bp.put("/<int:book_id>/assignment")
@role_required("Admin","Librarian")
def assign_book(book_id):
 p=request.get_json(silent=True);shelf_id=p.get("shelf_id") if isinstance(p,dict) else None
 if isinstance(shelf_id,bool) or not isinstance(shelf_id,int) or shelf_id<1:return _json_error(400,"Bad Request","shelf_id must be a positive integer.")
 c=get_db();c.execute("BEGIN IMMEDIATE")
 if not c.execute("SELECT 1 FROM books WHERE id=?",(book_id,)).fetchone():c.rollback();return _json_error(404,"Not Found","Book not found.")
 shelf=c.execute("SELECT * FROM library_shelves WHERE id=? AND is_active=1",(shelf_id,)).fetchone()
 if not shelf:c.rollback();return _json_error(404,"Not Found","Active shelf not found.")
 used=c.execute("SELECT COUNT(*) FROM book_shelf_assignments WHERE shelf_id=? AND book_id<>?",(shelf_id,book_id)).fetchone()[0]
 if used>=shelf["capacity"]:c.rollback();return _json_error(409,"Conflict","Shelf capacity has been reached.")
 c.execute("INSERT INTO book_shelf_assignments(book_id,shelf_id,assigned_by) VALUES(?,?,?) ON CONFLICT(book_id) DO UPDATE SET shelf_id=excluded.shelf_id,assigned_by=excluded.assigned_by,assigned_at=CURRENT_TIMESTAMP",(book_id,shelf_id,g.current_user["id"]));c.commit()
 return jsonify({"message":"Book location assigned."}),200

@shelves_bp.get("/search")
def search_shelf_catalog():
 q=(request.args.get("q") or "").strip()
 if not q:return _json_error(400,"Bad Request","Provide a book title, author, or ISBN query.")
 rows=get_db().execute("SELECT b.id,b.isbn,b.title,b.author,s.shelf_code,s.room,s.floor,s.section FROM books b JOIN book_shelf_assignments a ON a.book_id=b.id JOIN library_shelves s ON s.id=a.shelf_id WHERE s.is_active=1 AND (b.title LIKE ? OR b.author LIKE ? OR b.isbn LIKE ?) ORDER BY LOWER(b.title) LIMIT 50",(f"%{q}%",f"%{q}%",f"%{q}%")).fetchall()
 return jsonify({"locations":[dict(x) for x in rows],"total":len(rows)}),200

@shelves_bp.delete("/<int:shelf_id>")
@role_required("Admin")
def deactivate_shelf(shelf_id):
 c=get_db();row=c.execute("SELECT id FROM library_shelves WHERE id=?",(shelf_id,)).fetchone()
 if not row:return _json_error(404,"Not Found","Shelf not found.")
 c.execute("UPDATE library_shelves SET is_active=0 WHERE id=?",(shelf_id,));c.commit();return jsonify({"message":"Shelf deactivated."}),200
