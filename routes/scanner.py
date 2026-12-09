from flask import Blueprint,g,jsonify,request
from database.db import get_db
from routes.auth import _json_error,role_required
scanner_bp=Blueprint("scanner",__name__,url_prefix="/api/scanner")

def _record(conn,kind,value,record_id,outcome):
 conn.execute("INSERT INTO scanner_events(staff_user_id,scan_type,scanned_value,matched_record_id,outcome) VALUES(?,?,?,?,?)",(g.current_user["id"],kind,value,record_id,outcome));conn.commit()

@scanner_bp.post("/book")
@role_required("Admin","Librarian")
def scan_book():
 p=request.get_json(silent=True);code=p.get("barcode") if isinstance(p,dict) else None
 if not isinstance(code,str) or not code.strip() or len(code.strip())>80:return _json_error(400,"Bad Request","barcode is required and limited to 80 characters.")
 value=code.strip();c=get_db();row=c.execute("SELECT id,isbn,title,author,total_copies,available_copies FROM books WHERE isbn=?",(value,)).fetchone()
 if not row:_record(c,"book",value,None,"not_found");return _json_error(404,"Not Found","No catalog book matches this barcode/ISBN.")
 _record(c,"book",value,row["id"],"matched")
 active=c.execute("SELECT COUNT(*) FROM borrow_records WHERE book_id=? AND status IN ('borrowed','overdue')",(row["id"],)).fetchone()[0]
 return jsonify({"book":dict(row),"active_loans":active,"can_issue":row["available_copies"]>0}),200

@scanner_bp.post("/member")
@role_required("Admin","Librarian")
def scan_member():
 p=request.get_json(silent=True);value=p.get("member_code") if isinstance(p,dict) else None
 if not isinstance(value,str) or not value.strip() or len(value.strip())>120:return _json_error(400,"Bad Request","member_code is required.")
 value=value.strip();c=get_db();row=c.execute("SELECT id,full_name,email,is_active FROM users WHERE email=? AND role='Member'",(value.lower(),)).fetchone()
 if not row:_record(c,"member",value,None,"not_found");return _json_error(404,"Not Found","No member matches this code.")
 _record(c,"member",value,row["id"],"matched")
 borrows=c.execute("SELECT br.id,br.book_id,b.title,b.isbn,br.borrowed_at,br.due_date,br.status FROM borrow_records br JOIN books b ON b.id=br.book_id WHERE br.user_id=? AND br.status IN ('borrowed','overdue') ORDER BY br.due_date",(row["id"],)).fetchall()
 return jsonify({"member":dict(row),"active_loans":[dict(x) for x in borrows],"active_loan_count":len(borrows)}),200

@scanner_bp.get("/history")
@role_required("Admin","Librarian")
def scan_history():
 limit_raw=request.args.get("limit","50")
 try:limit=int(limit_raw)
 except ValueError:return _json_error(400,"Bad Request","limit must be an integer.")
 if not 1<=limit<=200:return _json_error(400,"Bad Request","limit must be between 1 and 200.")
 rows=get_db().execute("SELECT e.id,e.scan_type,e.scanned_value,e.matched_record_id,e.outcome,e.scanned_at,u.full_name AS staff_name FROM scanner_events e JOIN users u ON u.id=e.staff_user_id ORDER BY e.id DESC LIMIT ?",(limit,)).fetchall()
 return jsonify({"events":[dict(x) for x in rows],"total":len(rows)}),200
