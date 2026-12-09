import pytest
from app import create_app
from models.user import create_user
from database.db import get_db
@pytest.fixture
def client(tmp_path):
 p=tmp_path/"shelves.db";a=create_app({"TESTING":True,"DATABASE_PATH":str(p),"SQLALCHEMY_DATABASE_URI":f"sqlite:///{p}","SECRET_KEY":"test-secret"})
 with a.app_context():
  create_user("Lib","l@x.test",password="Password1",role="Librarian");c=get_db();c.execute("INSERT INTO books(isbn,title,author,total_copies,available_copies) VALUES('1234567890','Flask Guide','Writer',1,1)");c.commit()
 return a.test_client()
def test_shelf_capacity_and_book_location_search(client):
 client.post("/api/auth/login",json={"email":"l@x.test","password":"Password1"});s=client.post("/api/shelves",json={"shelf_code":"A-01","capacity":1});assert s.status_code==201;sid=s.get_json()["shelf_id"];assert client.put("/api/shelves/1/assignment",json={"shelf_id":sid}).status_code==200
 assert client.get("/api/shelves/search?q=Flask").get_json()["locations"][0]["shelf_code"]=="A-01"
def test_shelf_rejects_invalid_capacity(client):
 client.post("/api/auth/login",json={"email":"l@x.test","password":"Password1"});assert client.post("/api/shelves",json={"shelf_code":"A-02","capacity":0}).status_code==400
