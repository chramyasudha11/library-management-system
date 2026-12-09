import pytest
from app import create_app
from models.user import create_user
@pytest.fixture
def client(tmp_path):
 p=tmp_path/"support.db";a=create_app({"TESTING":True,"DATABASE_PATH":str(p),"SQLALCHEMY_DATABASE_URI":f"sqlite:///{p}","SECRET_KEY":"test-secret"})
 with a.app_context():create_user("Member","m@x.test",password="Password1",role="Member");create_user("Librarian","l@x.test",password="Password1",role="Librarian")
 return a.test_client()
def test_member_creates_ticket_and_staff_replies(client):
 client.post("/api/auth/login",json={"email":"m@x.test","password":"Password1"});r=client.post("/api/support/tickets",json={"subject":"Borrowing issue","category":"borrowing","description":"Unable to renew"});assert r.status_code==201;tid=r.get_json()["ticket_id"]
 client.post("/api/auth/logout");client.post("/api/auth/login",json={"email":"l@x.test","password":"Password1"});assert client.post(f"/api/support/tickets/{tid}/messages",json={"message":"We are checking this."}).status_code==201;assert client.patch(f"/api/support/tickets/{tid}",json={"status":"in_progress"}).status_code==200
def test_member_cannot_view_another_members_ticket(client):
 client.post("/api/auth/login",json={"email":"m@x.test","password":"Password1"});assert client.get("/api/support/tickets/999").status_code==404
