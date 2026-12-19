from copy import copy

import pytest
import sqlalchemy as sa
from sqlalchemy.orm import MappedColumn, Mapper, configure_mappers

from sqlalchemy_history.model_builder import copy_mapper_args
from tests import TestCase


class TestVersionModelBuilder(TestCase):
    def test_builds_relationship(self):
        assert self.Article.versions

    def test_versions_relationship_is_dynamic_by_default(self):
        assert sa.inspect(self.Article).relationships.versions.lazy == "dynamic"

    def test_parent_has_access_to_versioning_manager(self):
        assert self.Article.__versioning_manager__


class TestVersionModelBuilderConfiguresVersionClassesTogether(TestCase):
    def test_configures_mappers_once_for_all_version_classes(self, decl_base, versioning_options):
        for index in range(5):
            type(
                f"Model{index}",
                (decl_base,),
                {
                    "__tablename__": f"model_{index}",
                    "__versioned__": copy(versioning_options),
                    "id": sa.Column(sa.Integer, primary_key=True),
                },
            )
        configurations = []

        def count_configuration():
            configurations.append(None)

        sa.event.listen(Mapper, "after_configured", count_configuration)
        try:
            configure_mappers()
        finally:
            sa.event.remove(Mapper, "after_configured", count_configuration)

        # one configuration for the models, whose listener builds their version
        # classes, and one for all the version classes, however many there are
        assert len(configurations) == 2


class TestVersionModelBuilderWithCustomTableName(TestCase):
    """table_name configured via the class-level ``__versioned__`` dict."""

    def create_models(self, decl_base, versioning_options):
        class Article(decl_base):
            __tablename__ = "article"
            __versioned__ = {"table_name": "%s_user_defined"}

            id = sa.Column(sa.Integer, primary_key=True, autoincrement=True)
            name = sa.Column(sa.Unicode(255), nullable=False)

        self.Article = Article

    def test_version_class_name_uses_table_name_suffix(self):
        assert self.ArticleVersion.__name__ == "ArticleUserDefined"

    def test_version_table_name(self):
        assert self.ArticleVersion.__table__.name == "article_user_defined"


class TestVersionModelBuilderWithManagerTableName(TestCase):
    """table_name configured via ``make_versioned(options={"table_name": ...})``."""

    @pytest.fixture
    def versioning_options(self, decl_base):
        return {**super().get_default_versioning_options(decl_base), "table_name": "%s_user_defined"}

    def create_models(self, decl_base, versioning_options):
        class Article(decl_base):
            __tablename__ = "article"
            __versioned__ = {}

            id = sa.Column(sa.Integer, primary_key=True, autoincrement=True)
            name = sa.Column(sa.Unicode(255), nullable=False)

        self.Article = Article

    def test_version_class_name_uses_table_name_suffix(self):
        assert self.ArticleVersion.__name__ == "ArticleUserDefined"

    def test_version_table_name(self):
        assert self.ArticleVersion.__table__.name == "article_user_defined"


class TestVersionModelBuilderAsync(TestCase):
    @pytest.fixture
    def versioning_options(self, decl_base):
        return {**super().get_default_versioning_options(decl_base), "support_async": True}

    def test_versions_relationship_is_write_only_with_async_support(self):
        assert sa.inspect(self.Article).relationships.versions.lazy == "write_only"

    def test_versions_can_be_loaded_with_select(self, session):
        article = self.Article(name="testing")
        session.add(article)
        session.commit()

        versions = session.scalars(article.versions.select()).all()

        assert len(versions) == 1
        assert versions[0].name == "testing"


class TestGenericReprModelBuilder(TestCase):
    @pytest.fixture
    def versioning_options(self, decl_base):
        return {
            "create_models": self.should_create_models,
            "base_classes": None,
            "strategy": self.versioning_strategy,
            "support_async": False,
            "transaction_column_name": self.transaction_column_name,
            "end_transaction_column_name": self.end_transaction_column_name,
        }

    def test_version_cls_repr(self, session):
        # If no base classes specified only then generic_repr should be set
        article = self.Article(name="testing")
        session.add(article)
        session.commit()
        assert repr(article.versions[0]) == "ArticleVersion(id=1, transaction_id=1, operation_type=0)"


class TestNoGenericReprModelBuilder(TestCase):
    @pytest.fixture
    def versioning_options(self, decl_base):
        class ReprMixin:
            def __repr__(self):
                return f"Class_{self.__class__.__name__}(id={self.id})"

        return {
            "create_models": self.should_create_models,
            "base_classes": (decl_base, ReprMixin),
            "strategy": self.versioning_strategy,
            "support_async": False,
            "transaction_column_name": self.transaction_column_name,
            "end_transaction_column_name": self.end_transaction_column_name,
        }

    def test_version_cls_repr(self, session):
        # If no base classes specified only then generic_repr should be set
        article = self.Article(name="testing")
        session.add(article)
        session.commit()
        assert repr(article.versions[0]) == "Class_ArticleVersion(id=1)"


class TestCopyMapperArgs:
    def test_copy_mapper_args_with_mapped_column_polymorphic_on(self):
        # Test that copy_mapper_args handles MappedColumn for polymorphic_on
        class MockModel:
            __mapper_args__ = {"polymorphic_on": MappedColumn(sa.String(50), name="type")}

        args = copy_mapper_args(MockModel)
        assert args["polymorphic_on"] == "type"

    def test_copy_mapper_args_with_str_polymorphic_on(self):
        # Test that copy_mapper_args handles str for polymorphic_on

        class MockModel:
            __mapper_args__ = {"polymorphic_on": "type"}

        args = copy_mapper_args(MockModel)
        assert args["polymorphic_on"] == "type"

    def test_copy_mapper_args_with_column_polymorphic_on(self):
        # Test that copy_mapper_args handles Column for polymorphic_on

        column = sa.Column(sa.String(50), name="type")

        class MockModel:
            __mapper_args__ = {"polymorphic_on": column}

        args = copy_mapper_args(MockModel)
        assert args["polymorphic_on"] == "type"
