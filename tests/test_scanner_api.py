import pytest
from app import create_app
from models.user import create_user
from database.db import get_db
@pytest.fixture
def client(tmp_path):
 p=tmp_path/"scanner.db";a=create_app({"TESTING":True,"DATABASE_PATH":str(p),"SQLALCHEMY_DATABASE_URI":f"sqlite:///{p}","SECRET_KEY":"test-secret"})
 with a.app_context():
  create_user("Lib","l@x.test",password="Password1",role="Librarian");create_user("Member","m@x.test",password="Password1",role="Member");c=get_db();c.execute("INSERT INTO books(isbn,title,author,total_copies,available_copies) VALUES('9781234567890','Scanner Book','Writer',2,2)");c.commit()
 return a.test_client()
def test_staff_scans_book_and_reads_scan_history(client):
 client.post("/api/auth/login",json={"email":"l@x.test","password":"Password1"});r=client.post("/api/scanner/book",json={"barcode":"9781234567890"});assert r.status_code==200;assert r.get_json()["can_issue"] is True
 history=client.get("/api/scanner/history").get_json()["events"];assert history[0]["outcome"]=="matched"
def test_scanner_records_unmatched_book_code(client):
 client.post("/api/auth/login",json={"email":"l@x.test","password":"Password1"});assert client.post("/api/scanner/book",json={"barcode":"unknown-code"}).status_code==404;assert client.get("/api/scanner/history").get_json()["total"]==1
