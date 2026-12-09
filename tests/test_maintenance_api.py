import pytest
from app import create_app
from models.user import create_user
from database.db import get_db
@pytest.fixture
def client(tmp_path):
 p=tmp_path/"maintenance.db";a=create_app({"TESTING":True,"DATABASE_PATH":str(p),"SQLALCHEMY_DATABASE_URI":f"sqlite:///{p}","SECRET_KEY":"test-secret"})
 with a.app_context():
  create_user("Lib","l@x.test",password="Password1",role="Librarian");c=get_db();c.execute("INSERT INTO books(isbn,title,author,total_copies,available_copies) VALUES('1234567890','Book','Writer',1,1)");c.commit()
 return a.test_client()
def test_staff_reports_and_resolves_maintenance_issue(client):
 client.post("/api/auth/login",json={"email":"l@x.test","password":"Password1"});r=client.post("/api/maintenance",json={"book_id":1,"issue_type":"damaged","description":"Loose binding","priority":"high"});assert r.status_code==201;issue=r.get_json()["maintenance_id"]
 assert client.get("/api/maintenance?status=reported").get_json()["total"]==1
 assert client.patch(f"/api/maintenance/{issue}",json={"status":"resolved","resolution_note":"Rebound and checked"}).status_code==200
 assert client.patch(f"/api/maintenance/{issue}",json={"status":"in_repair"}).status_code==409
def test_maintenance_rejects_unknown_book(client):
 client.post("/api/auth/login",json={"email":"l@x.test","password":"Password1"});assert client.post("/api/maintenance",json={"book_id":999,"issue_type":"damaged","description":"Issue"}).status_code==404
