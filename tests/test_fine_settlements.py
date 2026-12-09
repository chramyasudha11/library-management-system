from __future__ import annotations

import pytest

from app import create_app
from database.db import get_db
from models.user import create_user


@pytest.fixture()
def settlement_env(tmp_path):
    db_file=tmp_path/"fine_settlements.db"
    app=create_app({"TESTING":True,"DATABASE_PATH":str(db_file)})
    with app.app_context():
        create_user("Settlement Librarian","lib@example.com",password="LibraryPass123!",role="Librarian")
        member=create_user("Fined Member","member@example.com",password="MemberPass123!",role="Member")
        conn=get_db()
        book=conn.execute("INSERT INTO books (isbn,title,author,total_copies,available_copies) VALUES ('9780132350884','Clean Code','Robert Martin',1,1)").lastrowid
        borrow=conn.execute("INSERT INTO borrow_records (user_id,book_id,due_date,status) VALUES (?,?,'2020-01-01','returned')",(member["id"],book)).lastrowid
        fine=conn.execute("INSERT INTO fines (borrow_record_id,user_id,days_overdue,amount,status) VALUES (?,?,5,12.5,'unpaid')",(borrow,member["id"])).lastrowid
        conn.commit()
    return app,app.test_client(),fine


def login(client,email="lib@example.com",password="LibraryPass123!"):
    return client.post("/api/auth/login",json={"email":email,"password":password})


def test_payment_records_method_reference_and_actor(settlement_env):
    app,client,fine=settlement_env
    login(client)
    response=client.post(f"/api/fine-settlements/{fine}",json={"action":"payment","payment_method":"upi","reference":"UPI-12345","notes":"Paid at counter"})
    assert response.status_code==201
    with app.app_context():
        row=get_db().execute("SELECT transaction_type,amount,payment_method,reference FROM fine_transactions WHERE fine_id=?",(fine,)).fetchone()
        assert (row["transaction_type"],row["amount"],row["payment_method"],row["reference"])==("payment",12.5,"upi","UPI-12345")
        assert get_db().execute("SELECT status FROM fines WHERE id=?",(fine,)).fetchone()["status"]=="paid"


def test_waiver_requires_reason_and_creates_ledger_entry(settlement_env):
    app,client,fine=settlement_env
    login(client)
    assert client.post(f"/api/fine-settlements/{fine}",json={"action":"waiver"}).status_code==400
    response=client.post(f"/api/fine-settlements/{fine}",json={"action":"waiver","notes":"Approved after review"})
    assert response.status_code==201
    with app.app_context():
        row=get_db().execute("SELECT transaction_type,notes FROM fine_transactions WHERE fine_id=?",(fine,)).fetchone()
        assert (row["transaction_type"],row["notes"])==("waiver","Approved after review")


def test_settlement_rejects_second_transaction_and_member_cannot_access(settlement_env):
    _,client,fine=settlement_env
    login(client)
    assert client.post(f"/api/fine-settlements/{fine}",json={"action":"payment","payment_method":"cash"}).status_code==201
    assert client.post(f"/api/fine-settlements/{fine}",json={"action":"payment","payment_method":"cash"}).status_code==409
    client.post("/api/auth/logout")
    login(client,"member@example.com","MemberPass123!")
    assert client.get("/api/fine-settlements/outstanding").status_code==403
