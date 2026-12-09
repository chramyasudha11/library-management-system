import pytest
from datetime import datetime,timedelta,timezone
from app import create_app
from models.user import create_user
from database.db import get_db
@pytest.fixture
def client(tmp_path):
 p=tmp_path/"rooms.db";a=create_app({"TESTING":True,"DATABASE_PATH":str(p),"SQLALCHEMY_DATABASE_URI":f"sqlite:///{p}","SECRET_KEY":"test-secret"})
 with a.app_context():
  create_user("Member","m@x.test",password="Password1",role="Member");c=get_db();c.execute("INSERT INTO library_rooms(name,capacity) VALUES('Study A',4)");c.commit()
 return a.test_client()
def test_room_booking_rejects_overlapping_slots(client):
 client.post("/api/auth/login",json={"email":"m@x.test","password":"Password1"});start=datetime.now(timezone.utc)+timedelta(days=1);end=start+timedelta(hours=1);payload={"starts_at":start.isoformat(),"ends_at":end.isoformat(),"purpose":"Group study"}
 assert client.post("/api/rooms/1/bookings",json=payload).status_code==201
 overlap={"starts_at":(start+timedelta(minutes=30)).isoformat(),"ends_at":(end+timedelta(minutes=30)).isoformat(),"purpose":"Another session"}
 assert client.post("/api/rooms/1/bookings",json=overlap).status_code==409
def test_room_booking_rejects_invalid_duration(client):
 client.post("/api/auth/login",json={"email":"m@x.test","password":"Password1"});start=datetime.now(timezone.utc)+timedelta(days=1)
 assert client.post("/api/rooms/1/bookings",json={"starts_at":start.isoformat(),"ends_at":(start+timedelta(hours=5)).isoformat(),"purpose":"Study"}).status_code==400
