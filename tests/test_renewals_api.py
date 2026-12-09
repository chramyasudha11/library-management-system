import pytest
from app import create_app
from models.user import create_user
from database.db import get_db
@pytest.fixture
def client(tmp_path):
 p=tmp_path/"renewals.db";a=create_app({"TESTING":True,"DATABASE_PATH":str(p),"SQLALCHEMY_DATABASE_URI":f"sqlite:///{p}","SECRET_KEY":"test-secret"})
 with a.app_context():
  create_user("Member","m@x.test",password="Password1",role="Member");create_user("Other","o@x.test",password="Password1",role="Member")
  c=get_db();c.execute("INSERT INTO books(isbn,title,author,total_copies,available_copies) VALUES('1234567890','Book','Writer',1,0)");c.execute("INSERT INTO borrow_records(user_id,book_id,due_date,status) VALUES(1,1,'2099-01-01','borrowed')");c.commit()
 return a.test_client()
def test_member_renews_loan_twice_and_cannot_exceed_limit(client):
 client.post("/api/auth/login",json={"email":"m@x.test","password":"Password1"})
 assert client.post("/api/circulation/1/renew").status_code==200
 assert client.post("/api/circulation/1/renew").status_code==200
 assert client.post("/api/circulation/1/renew").status_code==409
 assert client.get("/api/circulation/1/renewals").get_json()["total"]==2
def test_member_cannot_renew_another_members_loan(client):
 client.post("/api/auth/login",json={"email":"o@x.test","password":"Password1"})
 assert client.post("/api/circulation/1/renew").status_code==403
