import pytest
from app import create_app
from models.user import create_user

@pytest.fixture
def client(tmp_path):
 p=tmp_path/"events.db"; app=create_app({"TESTING":True,"DATABASE_PATH":str(p),"SQLALCHEMY_DATABASE_URI":f"sqlite:///{p}","SECRET_KEY":"test-secret"})
 with app.app_context(): create_user("Lib","lib@x.test",password="Password1",role="Librarian"); create_user("Mem","mem@x.test",password="Password1",role="Member")
 return app.test_client()
def login(c,email): assert c.post("/api/auth/login",json={"email":email,"password":"Password1"}).status_code==200
def test_event_registration_capacity_and_cancel(client):
 login(client,"lib@x.test"); r=client.post("/api/events",json={"title":"Python Workshop","starts_at":"2030-04-01T10:00:00Z","capacity":1}); assert r.status_code==201; event=r.get_json()["event_id"]
 login(client,"mem@x.test"); assert client.post(f"/api/events/{event}/register").status_code==201; assert client.post(f"/api/events/{event}/register").status_code==409; assert client.delete(f"/api/events/{event}/registration").status_code==200; assert client.get("/api/events/my-registrations").status_code==200
