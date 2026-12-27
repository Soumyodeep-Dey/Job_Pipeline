import os
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.schema import CreateSchema, DropSchema
from sqlalchemy.orm import sessionmaker
from sqlalchemy.engine import make_url

# Set the application engine before importing modules that bind a session factory.
test_url = os.environ.get("TEST_DATABASE_URL")
if not test_url:
    raise pytest.UsageError("Run test.ps1 or configure TEST_DATABASE_URL for a dedicated test server.")
url = make_url(test_url)
if url.drivername != "postgresql+psycopg" or url.database != "job_pipeline_test" or url.query:
    raise pytest.UsageError("TEST_DATABASE_URL must target the PostgreSQL database job_pipeline_test.")
os.environ["DATABASE_URL"] = test_url

from app.database import Base, get_db
from app.main import app
from app.models import Company


@pytest.fixture(autouse=True)
def isolate_master_selection(monkeypatch):
    monkeypatch.delenv("MASTER_RESUME_ID", raising=False)


@pytest.fixture
def pg_engine():
    """Give every test its own PostgreSQL search path, including raw SQL and Alembic."""
    schema = "test_" + uuid4().hex
    engine = create_engine(url, connect_args={"options": f"-csearch_path={schema}"})
    try:
        with engine.begin() as connection:
            connection.execute(CreateSchema(schema))
        try:
            yield engine
        finally:
            with engine.begin() as connection:
                connection.execute(DropSchema(schema, cascade=True))
    finally:
        engine.dispose()


@pytest.fixture
def session_factory(pg_engine):
    Base.metadata.create_all(pg_engine)
    factory = sessionmaker(bind=pg_engine, expire_on_commit=False)
    with factory() as db:
        db.add(Company(name="Atlan", name_key="atlan", domains=["Data"], career_pages=[], keyword_profiles=[]))
        db.commit()
    return factory


@pytest.fixture
def client(session_factory, monkeypatch):
    monkeypatch.setenv("AUTH_USERNAME", "test-owner")
    monkeypatch.setenv("AUTH_PASSWORD", "test-password-long-enough-for-tests")
    monkeypatch.delenv("PUBLIC_ORIGIN", raising=False)
    monkeypatch.setenv("DEPLOYMENT_MODE", "local")
    def override_db():
        with session_factory() as db:
            yield db

    app.dependency_overrides[get_db] = override_db
    # Tables are created above; do not run the production PostgreSQL startup hook.
    app.middleware_stack = None
    client = TestClient(app, base_url="http://localhost")
    client.auth = ("test-owner", "test-password-long-enough-for-tests")
    yield client
    client.close()
    app.dependency_overrides.clear()


def confirm_phase9(client, job_id):
    """Explicit synthetic confirmations for legacy preparation scenarios."""
    profile=client.get('/applicant-profile').json()
    if not profile['version']:
        response=client.put('/applicant-profile',json={'expected_version':0,'confirmed':True,'data':{
            'full_name':'Test Applicant','india_work_authorized':True,'requires_sponsorship':False,
            'work_modes':['remote','hybrid','on_site'],'willing_relocate_india':True,
            'current_city':'Bengaluru','experience_years':2,'notice_days':0}})
        assert response.status_code==200,response.text
    req=client.get('/jobs/'+job_id+'/requirements').json()
    if not req['review_current']:
        data=req['suggested']['data'] | {'india_eligible':True,'work_mode':'remote','unresolved_requirements':[]}
        response=client.put('/jobs/'+job_id+'/requirements',json={'expected_version':req['version'],
            'source_hash':req['source_hash'],'confirmed':True,'review_note':'Confirmed synthetic test requirements','data':data})
        assert response.status_code==200,response.text
