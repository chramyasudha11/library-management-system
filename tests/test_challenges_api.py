import pytest
from datetime import date,timedelta
from app import create_app
from models.user import create_user
@pytest.fixture
def client(tmp_path):
 p=tmp_path/"challenges.db";a=create_app({"TESTING":True,"DATABASE_PATH":str(p),"SQLALCHEMY_DATABASE_URI":f"sqlite:///{p}","SECRET_KEY":"test-secret"})
 with a.app_context():create_user("Lib","l@x.test",password="Password1",role="Librarian");create_user("Mem","m@x.test",password="Password1",role="Member")
 return a.test_client()
def test_member_joins_challenge_and_reads_progress(client):
 start=date.today().isoformat();end=(date.today()+timedelta(days=30)).isoformat()
 client.post("/api/auth/login",json={"email":"l@x.test","password":"Password1"});r=client.post("/api/reading-challenges",json={"title":"Summer Reading","target_books":5,"starts_on":start,"ends_on":end});assert r.status_code==201;cid=r.get_json()["challenge_id"]
 client.post("/api/auth/logout");client.post("/api/auth/login",json={"email":"m@x.test","password":"Password1"});assert client.post(f"/api/reading-challenges/{cid}/join").status_code==201;assert client.get("/api/reading-challenges/my-progress").get_json()["challenges"][0]["target_books"]==5
def test_challenge_rejects_invalid_target(client):
 client.post("/api/auth/login",json={"email":"l@x.test","password":"Password1"});r=client.post("/api/reading-challenges",json={"title":"Invalid","target_books":0,"starts_on":"2030-01-01","ends_on":"2030-02-01"});assert r.status_code==400
