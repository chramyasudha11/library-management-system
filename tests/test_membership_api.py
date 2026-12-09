import pytest
from app import create_app
from models.user import create_user
@pytest.fixture
def client(tmp_path):
 p=tmp_path/"membership.db";a=create_app({"TESTING":True,"DATABASE_PATH":str(p),"SQLALCHEMY_DATABASE_URI":f"sqlite:///{p}","SECRET_KEY":"test-secret"})
 with a.app_context():create_user("Lib","lib@x.test",password="Password1",role="Librarian");create_user("Mem","mem@x.test",password="Password1",role="Member")
 return a.test_client()
def test_staff_issues_and_member_views_membership(client):
 client.post("/api/auth/login",json={"email":"lib@x.test","password":"Password1"});r=client.put("/api/memberships/2",json={"membership_number":"LMS-0002","starts_on":"2030-01-01","expires_on":"2030-12-31"});assert r.status_code==200
 client.post("/api/auth/logout");client.post("/api/auth/login",json={"email":"mem@x.test","password":"Password1"});m=client.get("/api/memberships/me");assert m.status_code==200;assert m.get_json()["membership"]["membership_number"]=="LMS-0002"
def test_invalid_membership_dates_rejected(client):
 client.post("/api/auth/login",json={"email":"lib@x.test","password":"Password1"});r=client.put("/api/memberships/2",json={"membership_number":"LMS-0002","starts_on":"2031-01-01","expires_on":"2030-01-01"});assert r.status_code==400
