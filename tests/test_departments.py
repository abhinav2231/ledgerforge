from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)

def test_health_check():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "healthy", "service": "ledgerforge"}

def test_root_redirects_to_docs():
    response = client.get("/", follow_redirects=False)
    assert response.status_code == 307
    assert response.headers["location"] == "/docs"

def test_list_departments():
    response = client.get("/departments")
    assert response.status_code == 200
    data = response.json()
    assert isinstance(data, list)
    assert len(data) == 11

def test_list_departments_trailing_slash():
    response = client.get("/departments/")
    assert response.status_code == 200
    
    data = response.json()
    assert isinstance(data, list)
    assert len(data) == 11

def test_get_department_by_id():
    response = client.get("/departments/D01")
    assert response.status_code == 200
    data = response.json()
    assert data["department_id"] == "D01"
    assert data["department_name"] == "Engineering"

def test_get_department_not_found():
    response = client.get("/departments/D999")
    assert response.status_code == 404
    assert response.json() == {"detail": "Department 'D999' not found"}
