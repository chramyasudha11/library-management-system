import pytest
from app import create_app
from models.user import create_user
@pytest.fixture
def client(tmp_path):
 p=tmp_path/"digital.db";a=create_app({"TESTING":True,"DATABASE_PATH":str(p),"SQLALCHEMY_DATABASE_URI":f"sqlite:///{p}","SECRET_KEY":"test-secret"})
 with a.app_context():create_user("Lib","l@x.test",password="Password1",role="Librarian");create_user("Mem","m@x.test",password="Password1",role="Member")
 return a.test_client()
def test_staff_adds_resource_and_member_access_is_logged(client):
 client.post("/api/auth/login",json={"email":"l@x.test","password":"Password1"});r=client.post("/api/digital-resources",json={"title":"Python Guide","creator":"Library Team","resource_type":"ebook","access_url":"https://example.org/python"});assert r.status_code==201;rid=r.get_json()["resource_id"]
 client.post("/api/auth/logout");client.post("/api/auth/login",json={"email":"m@x.test","password":"Password1"});assert client.get(f"/api/digital-resources/{rid}").status_code==200
 client.post("/api/auth/logout");client.post("/api/auth/login",json={"email":"l@x.test","password":"Password1"});usage=client.get(f"/api/digital-resources/{rid}/usage").get_json()["usage"];assert usage["total_accesses"]==1;assert usage["unique_members"]==1
def test_digital_resource_rejects_non_http_url(client):
 client.post("/api/auth/login",json={"email":"l@x.test","password":"Password1"});r=client.post("/api/digital-resources",json={"title":"Unsafe","resource_type":"ebook","access_url":"javascript:alert(1)"});assert r.status_code==400


def test_digital_resource_access_requires_login(client):
    response = client.get("/api/digital-resources/1")
    assert response.status_code == 401
