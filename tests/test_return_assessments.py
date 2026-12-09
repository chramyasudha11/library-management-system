from __future__ import annotations

import pytest

from app import create_app
from database.db import get_db
from models.user import create_user


@pytest.fixture()
def returns_env(tmp_path):
    db_file=tmp_path/"returns.db"
    app=create_app({"TESTING":True,"DATABASE_PATH":str(db_file)})
    with app.app_context():
        create_user("Desk Librarian","lib@example.com",password="LibraryPass123!",role="Librarian")
        member=create_user("Borrower","member@example.com",password="MemberPass123!",role="Member")
        conn=get_db()
        book=conn.execute("INSERT INTO books (isbn,title,author,total_copies,available_copies) VALUES ('9780132350884','Clean Code','Robert Martin',3,2)").lastrowid
        borrow=conn.execute("INSERT INTO borrow_records (user_id,book_id,due_date,status) VALUES (?,?,'2099-01-01','borrowed')",(member["id"],book)).lastrowid
        conn.commit()
    return app,app.test_client(),book,borrow


def login(client):
    return client.post("/api/auth/login",json={"email":"lib@example.com","password":"LibraryPass123!"})


def test_good_return_restocks_and_records_assessment(returns_env):
    app,client,book,borrow=returns_env
    login(client)
    result=client.post(f"/api/circulation/return/{borrow}",json={"condition":"good"})
    assert result.status_code==200
    assert result.get_json()["assessment"]["inventory_action"]=="restocked"
    with app.app_context():
        assert get_db().execute("SELECT available_copies FROM books WHERE id=?",(book,)).fetchone()["available_copies"]==3


@pytest.mark.parametrize(("condition","expected_total","expected_available","action"),[
    ("damaged",3,2,"held_for_repair"),("lost",2,2,"written_off")
])
def test_damaged_and_lost_returns_do_not_restock(returns_env,condition,expected_total,expected_available,action):
    app,client,book,borrow=returns_env
    login(client)
    result=client.post(f"/api/circulation/return/{borrow}",json={"condition":condition,"notes":"Item returned in non-circulating condition"})
    assert result.status_code==200
    assert result.get_json()["assessment"]["inventory_action"]==action
    with app.app_context():
        row=get_db().execute("SELECT total_copies,available_copies FROM books WHERE id=?",(book,)).fetchone()
        assert (row["total_copies"],row["available_copies"])==(expected_total,expected_available)


def test_non_good_return_requires_notes_and_duplicate_return_is_blocked(returns_env):
    _,client,_,borrow=returns_env
    login(client)
    assert client.post(f"/api/circulation/return/{borrow}",json={"condition":"lost"}).status_code==400
    assert client.post(f"/api/circulation/return/{borrow}",json={"condition":"good"}).status_code==200
    assert client.post(f"/api/circulation/return/{borrow}",json={"condition":"good"}).status_code==409
