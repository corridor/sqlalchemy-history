import pytest
import sqlalchemy as sa
from sqlalchemy.orm.session import Session

from sqlalchemy_history import UnitOfWork, versioning_manager
from tests import TestCase


class TestSessions(TestCase):
    plugins = []

    def test_multiple_connections(self, session, engine):
        with engine.connect() as conn2, Session(bind=conn2) as session2:
            article = self.Article(name="Session1 article")
            article2 = self.Article(name="Session2 article")
            session.add(article)
            session2.add(article2)
            session.flush()
            session2.flush()

            session.commit()
            session2.commit()
            assert article.versions.all()[-1].transaction_id
            assert article2.versions.all()[-1].transaction_id > article.versions.all()[-1].transaction_id

    def test_connection_binded_to_engine(self, setup_tables, engine):
        with Session(bind=engine) as session2:
            article = self.Article(name="Session1 article")
            session2.add(article)
            session2.commit()
            assert article.versions.all()[-1].transaction_id

    def test_manual_transaction_creation(self, session):
        uow = versioning_manager.unit_of_work(session)
        transaction = uow.create_transaction(session)
        session.flush()
        assert transaction.id
        article = self.Article(name="Session1 article")
        session.add(article)
        session.flush()
        assert uow.current_transaction.id

        session.commit()
        assert article.versions.all()[-1].transaction_id

    def test_commit_without_objects(self, session):
        session.commit()


class TestUnitOfWork(TestCase):
    def test_with_session_arg(self, session):
        uow = versioning_manager.unit_of_work(session)
        assert isinstance(uow, UnitOfWork)


class TestExternalTransactionSession(TestCase):
    def test_session_with_external_transaction(self, setup_tables, engine):
        with engine.connect() as conn:
            t = conn.begin()
            with Session(bind=conn) as session:
                article = self.Article(name="My Session Article")
                session.add(article)
                session.flush()

            t.rollback()


class TestInvalidatedConnections(TestCase):
    """SQLAlchemy invalidates a connection whose statement was interrupted (a disconnect,
    an asyncio cancellation) and still fires the ``rollback`` event when it is rolled back."""

    @pytest.fixture
    def other_engine(self):
        engine = sa.create_engine("sqlite://")
        yield engine
        engine.dispose()

    def test_rollback_of_an_invalidated_connection(self, session, other_engine):
        article = self.Article(name="Article")
        session.add(article)
        session.flush()

        with other_engine.connect() as conn:
            conn.begin()
            conn.invalidate()
            conn.rollback()

        session.commit()
        assert article.versions.count() == 1

    def test_rollback_while_a_connection_with_a_unit_of_work_is_invalidated(self, session, other_engine):
        session.add(self.Article(name="Article"))
        session.flush()
        session.connection().invalidate()

        with other_engine.connect() as conn:
            conn.begin()
            conn.rollback()

        session.rollback()

    def test_commit_while_a_connection_with_a_unit_of_work_is_invalidated(self, session, other_engine):
        session.add(self.Article(name="Article"))
        session.flush()
        session.connection().invalidate()

        with Session(bind=other_engine) as other_session:
            versioning_manager.unit_of_work(other_session)
            other_session.commit()

        session.rollback()
