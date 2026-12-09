import pytest
from app import create_app
from models.user import create_user
from database.db import get_db
@pytest.fixture
def client(tmp_path):
 p=tmp_path/"lists.db";a=create_app({"TESTING":True,"DATABASE_PATH":str(p),"SQLALCHEMY_DATABASE_URI":f"sqlite:///{p}","SECRET_KEY":"test-secret"})
 with a.app_context():create_user("Member","m@x.test",password="Password1",role="Member");c=get_db();c.execute("INSERT INTO books(isbn,title,author,total_copies,available_copies) VALUES('1234567890','Book','Writer',1,1)");c.commit()
 x=a.test_client();x.post("/api/auth/login",json={"email":"m@x.test","password":"Password1"});return x
def test_reading_list_lifecycle(client):
 r=client.post("/api/member/reading-lists",json={"name":"Weekend reading"});assert r.status_code==201; lid=r.get_json()["list_id"]
 assert client.post(f"/api/member/reading-lists/{lid}/books",json={"book_id":1}).status_code==201
 assert client.get(f"/api/member/reading-lists/{lid}").get_json()["books"][0]["title"]=="Book"
 assert client.delete(f"/api/member/reading-lists/{lid}/books/1").status_code==200
 assert client.delete(f"/api/member/reading-lists/{lid}").status_code==200
