from io import BytesIO

from PIL import Image


def test_student_code_sequence(client, make_student):
    codes = [make_student(nickname=f"n{i}")["student_code"] for i in range(3)]
    assert codes == ["KM-0001", "KM-0002", "KM-0003"]


def test_student_code_continues_after_gap(client, session, make_student):
    from app.models import Student
    make_student()
    session.add(Student(student_code="KM-0041", nickname="x", first_name="y"))
    session.commit()
    assert make_student()["student_code"] == "KM-0042"


def test_create_requires_nickname_only(client):
    assert client.post("/api/students", json={"nickname": "", "first_name": "a"}).status_code == 422
    assert client.post("/api/students", json={"nickname": "a"}).status_code == 201  # first name may be blank


def test_search_and_update(client, make_student):
    make_student(nickname="มิว", first_name="สมหญิง")
    b = make_student(nickname="ต้น", first_name="สมชาย")
    assert [s["nickname"] for s in client.get("/api/students", params={"q": "ต้น"}).json()] == ["ต้น"]
    assert len(client.get("/api/students", params={"q": "สม"}).json()) == 2
    assert [s["nickname"] for s in client.get("/api/students", params={"q": "KM-0002"}).json()] == ["ต้น"]
    r = client.patch(f"/api/students/{b['id']}", json={"grade": "ม.2", "status": "inactive"})
    assert r.json()["grade"] == "ม.2" and r.json()["status"] == "inactive"
    assert len(client.get("/api/students", params={"status": "active"}).json()) == 1


def test_photo_upload(client, make_student):
    s = make_student()
    buf = BytesIO()
    Image.new("RGB", (1200, 1600), "red").save(buf, "PNG")
    r = client.post(f"/api/students/{s['id']}/photo", files={"file": ("p.png", buf.getvalue(), "image/png")})
    assert r.status_code == 200 and r.json()["has_photo"]
    img = client.get(f"/api/students/{s['id']}/photo")
    assert img.status_code == 200 and img.headers["content-type"] == "image/jpeg"
    assert max(Image.open(BytesIO(img.content)).size) <= 800
    bad = client.post(f"/api/students/{s['id']}/photo", files={"file": ("x.png", b"not an image", "image/png")})
    assert bad.status_code == 422


def test_issue_and_reissue_card_revokes_old(client, make_student, session):
    s = make_student()
    first = client.post(f"/api/students/{s['id']}/card").json()
    second = client.post(f"/api/students/{s['id']}/card").json()
    assert first["qr_token"] != second["qr_token"]
    history = client.get(f"/api/students/{s['id']}/cards").json()
    active = [c for c in history if c["revoked_at"] is None]
    assert len(active) == 1 and active[0]["id"] == second["id"]
    assert client.get(f"/api/students/{s['id']}").json()["active_card"]["id"] == second["id"]


def test_qr_token_contains_no_personal_data(carded_student):
    s, token = carded_student(nickname="มิว")
    assert len(token) >= 24
    for value in (s["nickname"], s["first_name"], s["student_code"], str(s["id"])):
        assert value not in token or len(value) < 2


def test_card_preview_png(client, carded_student):
    s, _ = carded_student()
    r = client.get(f"/api/students/{s['id']}/card.png")
    assert r.status_code == 200 and r.headers["content-type"] == "image/png"
    assert Image.open(BytesIO(r.content)).size == (1011, 638)


def test_card_pdf_many(client, make_student):
    ids = [make_student(nickname=f"n{i}")["id"] for i in range(12)]
    r = client.get("/api/cards/pdf", params={"student_ids": ",".join(map(str, ids))})
    assert r.status_code == 200 and r.content.startswith(b"%PDF")
    assert r.content.count(b"/Type /Page\n") + r.content.count(b"/Type /Page ") >= 2 or b"/Count 2" in r.content
    # students without a card got one issued
    assert all(client.get(f"/api/students/{i}").json()["active_card"] for i in ids)


def test_qr_png(client, carded_student, make_student):
    s, _ = carded_student()
    r = client.get(f"/api/students/{s['id']}/qr.png")
    assert r.status_code == 200 and r.headers["content-type"] == "image/png"
    assert client.get(f"/api/students/{make_student()['id']}/qr.png").status_code == 404
