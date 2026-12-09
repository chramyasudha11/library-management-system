from datetime import date, timedelta
from flask import Blueprint,g,jsonify,request
from database.db import get_db
from routes.auth import _json_error,role_required
renewals_bp=Blueprint("renewals",__name__,url_prefix="/api/circulation")
MAX_RENEWALS=2
RENEWAL_DAYS=14

@renewals_bp.post("/<int:record_id>/renew")
@role_required("Member")
def renew_loan(record_id):
 c=get_db();c.execute("BEGIN IMMEDIATE")
 row=c.execute("SELECT id,user_id,book_id,due_date,status FROM borrow_records WHERE id=?",(record_id,)).fetchone()
 if not row:c.rollback();return _json_error(404,"Not Found","Borrow record not found.")
 if row["user_id"]!=g.current_user["id"]:c.rollback();return _json_error(403,"Forbidden","You can renew only your own loans.")
 if row["status"]!="borrowed":c.rollback();return _json_error(409,"Conflict","Only active loans can be renewed.")
 today=date.today().isoformat()
 if row["due_date"]<today:c.rollback();return _json_error(409,"Conflict","Overdue loans cannot be renewed.")
 pending=c.execute("SELECT 1 FROM reservations WHERE book_id=? AND status IN ('pending','ready') AND user_id<>? LIMIT 1",(row["book_id"],row["user_id"])).fetchone()
 if pending:c.rollback();return _json_error(409,"Conflict","This book has another member waiting; renewal is unavailable.")
 count=c.execute("SELECT COUNT(*) FROM borrow_renewals WHERE borrow_record_id=?",(record_id,)).fetchone()[0]
 if count>=MAX_RENEWALS:c.rollback();return _json_error(409,"Conflict","Maximum renewals reached.")
 try:new_due=(date.fromisoformat(row["due_date"])+timedelta(days=RENEWAL_DAYS)).isoformat()
 except ValueError:c.rollback();return _json_error(409,"Conflict","The stored due date is invalid.")
 c.execute("UPDATE borrow_records SET due_date=? WHERE id=?",(new_due,record_id))
 c.execute("INSERT INTO borrow_renewals(borrow_record_id,renewed_by,previous_due_date,new_due_date,renewal_number) VALUES(?,?,?,?,?)",(record_id,g.current_user["id"],row["due_date"],new_due,count+1));c.commit()
 return jsonify({"message":"Loan renewed.","previous_due_date":row["due_date"],"due_date":new_due,"renewals_used":count+1,"renewals_remaining":MAX_RENEWALS-count-1}),200

@renewals_bp.get("/<int:record_id>/renewals")
@role_required("Admin","Librarian","Member")
def renewal_history(record_id):
 c=get_db();loan=c.execute("SELECT user_id FROM borrow_records WHERE id=?",(record_id,)).fetchone()
 if not loan:return _json_error(404,"Not Found","Borrow record not found.")
 if g.current_user["role"]=="Member" and loan["user_id"]!=g.current_user["id"]:return _json_error(403,"Forbidden","You can view only your own renewal history.")
 rows=c.execute("SELECT renewal_number,previous_due_date,new_due_date,renewed_at FROM borrow_renewals WHERE borrow_record_id=? ORDER BY renewal_number",(record_id,)).fetchall()
 return jsonify({"renewals":[dict(x) for x in rows],"total":len(rows),"maximum":MAX_RENEWALS}),200
