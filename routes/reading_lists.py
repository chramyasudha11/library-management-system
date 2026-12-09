from flask import Blueprint,g,jsonify,request
from database.db import get_db
from routes.auth import _json_error,role_required
reading_lists_bp=Blueprint("reading_lists",__name__,url_prefix="/api/member/reading-lists")

@reading_lists_bp.get("")
@role_required("Member")
def list_lists():
 rows=get_db().execute("SELECT l.id,l.name,l.description,l.created_at,COUNT(lb.book_id) AS book_count FROM reading_lists l LEFT JOIN reading_list_books lb ON lb.reading_list_id=l.id WHERE l.user_id=? GROUP BY l.id ORDER BY l.updated_at DESC",(g.current_user["id"],)).fetchall()
 return jsonify({"reading_lists":[dict(x) for x in rows]}),200

@reading_lists_bp.post("")
@role_required("Member")
def create_list():
 p=request.get_json(silent=True)
 if not isinstance(p,dict) or not isinstance(p.get("name"),str) or not p["name"].strip() or len(p["name"].strip())>100:return _json_error(400,"Bad Request","name is required and must be at most 100 characters.")
 c=get_db()
 try:cur=c.execute("INSERT INTO reading_lists(user_id,name,description) VALUES(?,?,?)",(g.current_user["id"],p["name"].strip(),(p.get("description") or "").strip()));c.commit()
 except Exception as exc:
  c.rollback()
  if "UNIQUE" in str(exc):return _json_error(409,"Conflict","A list with this name already exists.")
  raise
 return jsonify({"message":"Reading list created.","list_id":cur.lastrowid}),201

@reading_lists_bp.get("/<int:list_id>")
@role_required("Member")
def get_list(list_id):
 c=get_db();l=c.execute("SELECT * FROM reading_lists WHERE id=? AND user_id=?",(list_id,g.current_user["id"])).fetchone()
 if not l:return _json_error(404,"Not Found","Reading list not found.")
 books=c.execute("SELECT b.id,b.isbn,b.title,b.author,lb.added_at FROM reading_list_books lb JOIN books b ON b.id=lb.book_id WHERE lb.reading_list_id=? ORDER BY lb.added_at DESC",(list_id,)).fetchall()
 return jsonify({"reading_list":dict(l),"books":[dict(x) for x in books]}),200

@reading_lists_bp.post("/<int:list_id>/books")
@role_required("Member")
def add_book(list_id):
 p=request.get_json(silent=True); book_id=p.get("book_id") if isinstance(p,dict) else None
 if isinstance(book_id,bool) or not isinstance(book_id,int) or book_id<1:return _json_error(400,"Bad Request","book_id must be a positive integer.")
 c=get_db()
 if not c.execute("SELECT 1 FROM reading_lists WHERE id=? AND user_id=?",(list_id,g.current_user["id"])).fetchone():return _json_error(404,"Not Found","Reading list not found.")
 if not c.execute("SELECT 1 FROM books WHERE id=?",(book_id,)).fetchone():return _json_error(404,"Not Found","Book not found.")
 try:c.execute("INSERT INTO reading_list_books(reading_list_id,book_id) VALUES(?,?)",(list_id,book_id));c.commit()
 except Exception:return _json_error(409,"Conflict","Book is already in this list.")
 return jsonify({"message":"Book added to reading list."}),201

@reading_lists_bp.delete("/<int:list_id>/books/<int:book_id>")
@role_required("Member")
def remove_book(list_id,book_id):
 c=get_db();owns=c.execute("SELECT 1 FROM reading_lists WHERE id=? AND user_id=?",(list_id,g.current_user["id"])).fetchone()
 if not owns:return _json_error(404,"Not Found","Reading list not found.")
 cur=c.execute("DELETE FROM reading_list_books WHERE reading_list_id=? AND book_id=?",(list_id,book_id));c.commit()
 if not cur.rowcount:return _json_error(404,"Not Found","Book is not in this list.")
 return jsonify({"message":"Book removed."}),200

@reading_lists_bp.delete("/<int:list_id>")
@role_required("Member")
def delete_list(list_id):
 c=get_db();cur=c.execute("DELETE FROM reading_lists WHERE id=? AND user_id=?",(list_id,g.current_user["id"]));c.commit()
 if not cur.rowcount:return _json_error(404,"Not Found","Reading list not found.")
 return jsonify({"message":"Reading list deleted."}),200
