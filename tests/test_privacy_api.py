import pytest
from app import create_app
from models.user import create_user
@pytest.fixture
def client(tmp_path):
 p=tmp_path/"privacy.db";a=create_app({"TESTING":True,"DATABASE_PATH":str(p),"SQLALCHEMY_DATABASE_URI":f"sqlite:///{p}","SECRET_KEY":"test-secret"})
 with a.app_context():create_user("Member","m@x.test",password="Password1",role="Member");create_user("Admin","a@x.test",password="Password1",role="Admin")
 return a.test_client()
def test_member_exports_data_and_submits_privacy_request(client):
 client.post("/api/auth/login",json={"email":"m@x.test","password":"Password1"});data=client.get("/api/privacy/export");assert data.status_code==200;assert data.get_json()["profile"]["email"]=="m@x.test"
 r=client.post("/api/privacy/requests",json={"request_type":"account_closure","details":"Please close my account"});assert r.status_code==201;assert client.get("/api/privacy/requests").get_json()["requests"][0]["status"]=="submitted"
def test_duplicate_pending_privacy_request_is_rejected(client):
 client.post("/api/auth/login",json={"email":"m@x.test","password":"Password1"});payload={"request_type":"data_correction","details":"Correct name"};assert client.post("/api/privacy/requests",json=payload).status_code==201;assert client.post("/api/privacy/requests",json=payload).status_code==409
def test_admin_can_review_privacy_request(client):
 client.post("/api/auth/login",json={"email":"m@x.test","password":"Password1"});rid=client.post("/api/privacy/requests",json={"request_type":"data_correction"}).get_json()["request_id"];client.post("/api/auth/logout");client.post("/api/auth/login",json={"email":"a@x.test","password":"Password1"});assert client.patch(f"/api/privacy/requests/{rid}",json={"status":"under_review","staff_note":"Reviewing"}).status_code==200
