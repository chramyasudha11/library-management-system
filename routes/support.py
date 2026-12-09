from flask import Blueprint,g,jsonify,request
from database.db import get_db
from routes.auth import _json_error,role_required
support_bp=Blueprint("support",__name__,url_prefix="/api/support")
CATEGORIES=("account","borrowing","reservation","fine","catalog","other")
STATUSES=("open","in_progress","waiting_member","resolved","closed")

@support_bp.post("/tickets")
@role_required("Member","Admin","Librarian")
def create_ticket():
 p=request.get_json(silent=True)
 if not isinstance(p,dict):return _json_error(400,"Bad Request","A JSON object is required.")
 subject=p.get("subject");category=p.get("category");desc=p.get("description");priority=p.get("priority","normal")
 if not isinstance(subject,str) or not subject.strip() or len(subject.strip())>160:return _json_error(400,"Bad Request","subject is required and limited to 160 characters.")
 if category not in CATEGORIES:return _json_error(400,"Bad Request","Invalid category.")
 if not isinstance(desc,str) or not desc.strip() or len(desc.strip())>5000:return _json_error(400,"Bad Request","description is required and limited to 5000 characters.")
 if priority not in ("low","normal","high"):return _json_error(400,"Bad Request","Invalid priority.")
 c=get_db();cur=c.execute("INSERT INTO support_tickets(user_id,subject,category,description,priority) VALUES(?,?,?,?,?)",(g.current_user["id"],subject.strip(),category,desc.strip(),priority));c.execute("INSERT INTO support_ticket_messages(ticket_id,sender_id,message) VALUES(?,?,?)",(cur.lastrowid,g.current_user["id"],desc.strip()));c.commit()
 return jsonify({"ticket_id":cur.lastrowid,"message":"Support ticket created."}),201

@support_bp.get("/tickets")
@role_required("Member","Admin","Librarian")
def list_tickets():
 c=get_db();staff=g.current_user["role"] in ("Admin","Librarian")
 rows=c.execute("SELECT t.id,t.user_id,t.subject,t.category,t.priority,t.status,t.assigned_to,t.created_at,t.updated_at,u.full_name AS member_name FROM support_tickets t JOIN users u ON u.id=t.user_id"+("" if staff else " WHERE t.user_id=?")+" ORDER BY CASE t.priority WHEN 'high' THEN 0 WHEN 'normal' THEN 1 ELSE 2 END,t.updated_at DESC",() if staff else (g.current_user["id"],)).fetchall()
 return jsonify({"tickets":[dict(x) for x in rows]}),200

@support_bp.get("/tickets/<int:ticket_id>")
@role_required("Member","Admin","Librarian")
def ticket_detail(ticket_id):
 c=get_db();ticket=c.execute("SELECT * FROM support_tickets WHERE id=?",(ticket_id,)).fetchone()
 if not ticket:return _json_error(404,"Not Found","Ticket not found.")
 if g.current_user["role"]=="Member" and ticket["user_id"]!=g.current_user["id"]:return _json_error(403,"Forbidden","You can view only your own tickets.")
 messages=c.execute("SELECT m.id,m.sender_id,u.full_name AS sender,m.message,m.created_at FROM support_ticket_messages m JOIN users u ON u.id=m.sender_id WHERE m.ticket_id=? ORDER BY m.id",(ticket_id,)).fetchall()
 return jsonify({"ticket":dict(ticket),"messages":[dict(x) for x in messages]}),200

@support_bp.post("/tickets/<int:ticket_id>/messages")
@role_required("Member","Admin","Librarian")
def add_message(ticket_id):
 p=request.get_json(silent=True);message=p.get("message") if isinstance(p,dict) else None
 if not isinstance(message,str) or not message.strip() or len(message.strip())>5000:return _json_error(400,"Bad Request","message is required and limited to 5000 characters.")
 c=get_db();ticket=c.execute("SELECT * FROM support_tickets WHERE id=?",(ticket_id,)).fetchone()
 if not ticket:return _json_error(404,"Not Found","Ticket not found.")
 staff=g.current_user["role"] in ("Admin","Librarian")
 if not staff and ticket["user_id"]!=g.current_user["id"]:return _json_error(403,"Forbidden","You can reply only to your own tickets.")
 if ticket["status"] in ("resolved","closed") and not staff:return _json_error(409,"Conflict","This ticket is closed for member replies.")
 c.execute("INSERT INTO support_ticket_messages(ticket_id,sender_id,message) VALUES(?,?,?)",(ticket_id,g.current_user["id"],message.strip()))
 c.execute("UPDATE support_tickets SET status=?,updated_at=CURRENT_TIMESTAMP WHERE id=?",("waiting_member" if staff else "open",ticket_id));c.commit()
 return jsonify({"message":"Reply added."}),201

@support_bp.patch("/tickets/<int:ticket_id>")
@role_required("Admin","Librarian")
def update_ticket(ticket_id):
 p=request.get_json(silent=True)
 if not isinstance(p,dict) or p.get("status") not in STATUSES:return _json_error(400,"Bad Request","A valid ticket status is required.")
 c=get_db();row=c.execute("SELECT id FROM support_tickets WHERE id=?",(ticket_id,)).fetchone()
 if not row:return _json_error(404,"Not Found","Ticket not found.")
 assignee=p.get("assigned_to")
 if assignee is not None and (isinstance(assignee,bool) or not isinstance(assignee,int) or not c.execute("SELECT 1 FROM users WHERE id=? AND role IN ('Admin','Librarian') AND is_active=1",(assignee,)).fetchone()):return _json_error(400,"Bad Request","assigned_to must identify active staff.")
 resolution=p.get("resolution","")
 if not isinstance(resolution,str) or len(resolution)>2000:return _json_error(400,"Bad Request","resolution is too long.")
 c.execute("UPDATE support_tickets SET status=?,assigned_to=COALESCE(?,assigned_to),resolution=?,updated_at=CURRENT_TIMESTAMP WHERE id=?",(p["status"],assignee,resolution.strip() or None,ticket_id));c.commit()
 return jsonify({"message":"Ticket updated."}),200
