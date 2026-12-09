from flask import Blueprint,g,jsonify,request
from database.db import get_db
from routes.auth import _json_error,role_required
reviews_bp=Blueprint("reviews",__name__,url_prefix="/api/books")

@reviews_bp.get("/<int:book_id>/reviews")
def list_reviews(book_id):
 c=get_db(); book=c.execute("SELECT id FROM books WHERE id=?",(book_id,)).fetchone()
 if not book:return _json_error(404,"Not Found","Book not found.")
 rows=c.execute("SELECT r.id,r.rating,r.review,r.created_at,r.updated_at,u.full_name FROM book_reviews r JOIN users u ON u.id=r.user_id WHERE r.book_id=? ORDER BY r.updated_at DESC",(book_id,)).fetchall()
 summary=c.execute("SELECT COUNT(*) AS count,ROUND(AVG(rating),2) AS average FROM book_reviews WHERE book_id=?",(book_id,)).fetchone()
 return jsonify({"reviews":[dict(x) for x in rows],"summary":dict(summary)}),200

@reviews_bp.put("/<int:book_id>/review")
@role_required("Member")
def upsert_review(book_id):
 p=request.get_json(silent=True)
 if not isinstance(p,dict):return _json_error(400,"Bad Request","A JSON object is required.")
 rating=p.get("rating"); review=p.get("review","")
 if isinstance(rating,bool) or not isinstance(rating,int) or rating<1 or rating>5:return _json_error(400,"Bad Request","rating must be an integer from 1 to 5.")
 if not isinstance(review,str) or len(review)>2000:return _json_error(400,"Bad Request","review must be text no longer than 2000 characters.")
 c=get_db()
 if not c.execute("SELECT 1 FROM books WHERE id=?",(book_id,)).fetchone():return _json_error(404,"Not Found","Book not found.")
 c.execute("""INSERT INTO book_reviews(book_id,user_id,rating,review) VALUES(?,?,?,?) ON CONFLICT(book_id,user_id) DO UPDATE SET rating=excluded.rating,review=excluded.review,updated_at=CURRENT_TIMESTAMP""",(book_id,g.current_user["id"],rating,review.strip() or None));c.commit()
 return jsonify({"message":"Review saved."}),200

@reviews_bp.delete("/<int:book_id>/review")
@role_required("Member")
def delete_review(book_id):
 c=get_db(); cur=c.execute("DELETE FROM book_reviews WHERE book_id=? AND user_id=?",(book_id,g.current_user["id"]));c.commit()
 if not cur.rowcount:return _json_error(404,"Not Found","Review not found.")
 return jsonify({"message":"Review deleted."}),200
