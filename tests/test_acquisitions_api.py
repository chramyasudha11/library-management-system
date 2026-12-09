import pytest
from app import create_app
from models.user import create_user
@pytest.fixture
def client(tmp_path):
 p=tmp_path/"acq.db";a=create_app({"TESTING":True,"DATABASE_PATH":str(p),"SQLALCHEMY_DATABASE_URI":f"sqlite:///{p}","SECRET_KEY":"test-secret"})
 with a.app_context():create_user("Admin","a@x.test",password="Password1",role="Admin");create_user("Lib","l@x.test",password="Password1",role="Librarian")
 return a.test_client()
def test_acquisition_approval_and_receipt(client):
 client.post("/api/auth/login",json={"email":"l@x.test","password":"Password1"});r=client.post("/api/acquisitions",json={"title":"Database Systems","author":"Author","quantity":5,"estimated_cost":2500});assert r.status_code==201;rid=r.get_json()["request_id"]
 client.post("/api/auth/logout");client.post("/api/auth/login",json={"email":"a@x.test","password":"Password1"});assert client.patch(f"/api/acquisitions/{rid}",json={"status":"approved"}).status_code==200;assert client.patch(f"/api/acquisitions/{rid}",json={"status":"received"}).status_code==200
def test_invalid_quantity_is_rejected(client):
 client.post("/api/auth/login",json={"email":"l@x.test","password":"Password1"});assert client.post("/api/acquisitions",json={"title":"Book","author":"Writer","quantity":0}).status_code==400
