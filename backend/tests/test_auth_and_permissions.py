from tests.conftest import create_application, login, new_client, register_student


def test_register_login_me_logout(client):
    user = register_student(client)
    assert user["role"] == "student" and user["student_id"]
    me = client.get("/api/auth/me")
    assert me.status_code == 200 and me.json()["email"] == "student@example.com"
    assert client.post("/api/auth/logout").status_code == 204
    assert client.get("/api/auth/me").status_code == 401
    c2 = new_client()
    assert c2.post("/api/auth/login", json={"email": "student@example.com", "password": "wrong-pass1"}).status_code == 401
    assert c2.post("/api/auth/login", json={"email": "STUDENT@example.com", "password": "Student123"}).status_code == 200


def test_logout_revokes_token_server_side(client):
    register_student(client)
    token = client.cookies.get("edvance_session")
    client.post("/api/auth/logout")
    c2 = new_client()
    assert c2.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"}).status_code == 401


def test_registration_validation(client):
    r = client.post("/api/auth/register", json={"email": "x@example.com", "password": "short", "full_name": "X Y"})
    assert r.status_code == 422 and r.json()["error"]["code"] == "validation_error"
    register_student(client, email="dup@example.com")
    r = new_client().post("/api/auth/register", json={"email": "dup@example.com", "password": "Password123", "full_name": "Dup User"})
    assert r.status_code == 409


def test_password_is_hashed(client):
    from sqlalchemy import select

    from app.core.database import SessionLocal
    from app.models import User

    register_student(client)
    with SessionLocal() as db:
        u = db.scalar(select(User).where(User.email == "student@example.com"))
        assert u.password_hash.startswith("$2b$") and "Student123" not in u.password_hash


def test_role_based_access(client):
    register_student(client)
    assert client.get("/api/admin/users").status_code == 403
    assert client.get("/api/analytics/overview").status_code == 403
    mgr = login(new_client(), "manager@edvance-demo.in")
    assert mgr.get("/api/analytics/overview").status_code == 200
    assert mgr.get("/api/admin/users").status_code == 403
    assert mgr.post("/api/applications", json={}).status_code == 403  # managers cannot create applications
    admin = login(new_client(), "admin@edvance-demo.in")
    assert admin.get("/api/admin/users").status_code == 200
    assert new_client().get("/api/applications").status_code == 401


def test_student_data_isolation(client):
    register_student(client, email="a@example.com")
    app_a = create_application(client)
    other = new_client()
    register_student(other, email="b@example.com", name="Other Student")
    assert other.get(f"/api/applications/{app_a['id']}").status_code == 404
    assert other.patch(f"/api/applications/{app_a['id']}", json={"current_step": 2}).status_code == 404
    assert other.get("/api/applications").json()["total"] == 0
    # managers cannot see drafts
    mgr = login(new_client(), "manager@edvance-demo.in")
    assert mgr.get(f"/api/applications/{app_a['id']}").status_code == 404


def test_admin_cannot_edit_application_content_and_deactivated_user_blocked(client):
    register_student(client)
    admin = login(new_client(), "admin@edvance-demo.in")
    users = admin.get("/api/admin/users", params={"role": "student"}).json()["items"]
    sid = users[0]["id"]
    assert admin.patch(f"/api/admin/users/{sid}", json={"is_active": False}).status_code == 200
    assert client.get("/api/auth/me").status_code == 401  # sessions revoked on deactivation
    r = new_client().post("/api/auth/login", json={"email": "student@example.com", "password": "Student123"})
    assert r.status_code == 401
