from fastapi.testclient import TestClient
from app.main import app, Credentials, BusinessInput, ph, digest, db
from pydantic import ValidationError
import pytest
from datetime import date
client=TestClient(app)
def test_health(): assert client.get('/health').json()=={'status':'ok','database':'not checked'}
def test_email(): assert Credentials(email=' A@B.com ',password='long-password').email=='a@b.com'
def test_short_password():
    with pytest.raises(ValidationError): Credentials(email='a@b.com',password='short')
def test_money():
    with pytest.raises(ValidationError): BusinessInput(name='A',industry='B',size='small',opening_balance=-1,opening_date=date.today(),reserve=0)
def test_default_currency(): assert BusinessInput(name='A',industry='B',size='small',opening_balance=100,opening_date=date.today(),reserve=0).currency=='INR'
def test_hash():
    password='long-password'; hashed=ph.hash(password); assert hashed!=password and ph.verify(hashed,password)
def test_origin(): assert client.post('/api/v1/auth/login',headers={'Origin':'https://untrusted.example'},json={}).status_code==403
def test_unauthenticated():
    app.dependency_overrides[db]=lambda: None
    try: assert client.get('/api/v1/auth/me').status_code==401
    finally: app.dependency_overrides.clear()
def test_openapi(): assert '/api/v1/business' in client.get('/openapi.json').json()['paths']
def test_database_url_normalization(monkeypatch):
    from app.shared import database_url
    monkeypatch.delenv('POSTGRES_PASSWORD', raising=False)
    monkeypatch.setenv('DATABASE_URL', 'postgres://u:p@host:5432/db')
    assert database_url() == 'postgresql+psycopg://u:p@host:5432/db'
    monkeypatch.setenv('DATABASE_URL', 'postgresql://u:p@host:5432/db')
    assert database_url() == 'postgresql+psycopg://u:p@host:5432/db'
    monkeypatch.setenv('DATABASE_URL', 'sqlite:///test.db')
    with pytest.raises(RuntimeError):
        database_url()
def test_render_external_origin_allowed(monkeypatch):
    monkeypatch.setenv('RENDER_EXTERNAL_URL', 'https://cashpilot-ai.onrender.com')
    app.dependency_overrides[db] = lambda: None
    try:
        assert client.post('/api/v1/auth/login', headers={'Origin': 'https://cashpilot-ai.onrender.com'}, json={}).status_code == 422
        assert client.post('/api/v1/auth/login', headers={'Origin': 'https://untrusted.example'}, json={}).status_code == 403
    finally:
        app.dependency_overrides.clear()
