import csv

from django.contrib.contenttypes.models import ContentType
from django.test.testcases import TestCase
from django.utils.dateparse import parse_datetime
from django.utils.timezone import now

from authentik.admin.files.tests.utils import FileTestFileBackendMixin
from authentik.core.models import Group, User
from authentik.core.tests.utils import create_test_user
from authentik.enterprise.reports.models import DataExport
from authentik.enterprise.reports.serializers import ExportUserSerializer
from authentik.enterprise.tests import enterprise_test


@enterprise_test()
class TestUserExport(FileTestFileBackendMixin, TestCase):
    def setUp(self) -> None:
        super().setUp()

        self.u1 = create_test_user(username="a")
        self.u1.assign_perms_to_managed_role("authentik_core.view_user")
        self.u2 = create_test_user(username="b", path="abcd")
        self.u1.assign_perms_to_managed_role("authentik_core.view_user")

    def _read_export(self, filename):
        with open(f"{self.reports_backend_path}/reports/public/{filename}") as f:
            reader = csv.DictReader(f)
            return list(reader)

    def test_generate_user_export(self):
        export = DataExport.objects.create(
            content_type=ContentType.objects.get_for_model(User),
            requested_by=self.u1,
            query_params={"email": str(self.u1.email)},
        )
        export.generate()

        self.assertEqual(export.completed, True)
        data = self._read_export(export.file)
        self.assertEqual(len(data), 1)
        self.assertEqual(data[0]["Username"], self.u1.username)

    def test_groups_and_last_login_columns(self):
        """Export includes the user's group names and last login date"""
        group_a = Group.objects.create(name="export-group-a")
        group_b = Group.objects.create(name="export-group-b")
        group_a.users.add(self.u1)
        group_b.users.add(self.u1)
        last_login = now().replace(microsecond=0)
        self.u1.last_login = last_login
        self.u1.save()

        export = DataExport.objects.create(
            content_type=ContentType.objects.get_for_model(User),
            requested_by=self.u1,
            query_params={"username": self.u1.username},
        )
        export.generate()

        fields = ExportUserSerializer().fields
        data = self._read_export(export.file)
        self.assertEqual(len(data), 1)
        row = data[0]
        self.assertEqual(
            set(row[fields["groups"].label].split(",")),
            {"export-group-a", "export-group-b"},
        )
        self.assertEqual(parse_datetime(row[fields["last_login"].label]), last_login)

    def test_path_filter(self):
        export = DataExport.objects.create(
            content_type=ContentType.objects.get_for_model(User),
            requested_by=self.u1,
            query_params={"path": str(self.u2.path)},
        )
        records = list(export.get_queryset())
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0], self.u2)

    def test_search_filter(self):
        export = DataExport.objects.create(
            content_type=ContentType.objects.get_for_model(User),
            requested_by=self.u1,
            query_params={"search": f'username = "{self.u2.username}"'},
        )
        records = list(export.get_queryset())
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0], self.u2)

    def test_ordering(self):
        export = DataExport.objects.create(
            content_type=ContentType.objects.get_for_model(User),
            requested_by=self.u1,
            query_params={"ordering": "-username"},
        )
        records = list(export.get_queryset())
        self.assertGreaterEqual(records[0].username, records[-1].username)
        export = DataExport.objects.create(
            content_type=ContentType.objects.get_for_model(User),
            requested_by=self.u1,
            query_params={"ordering": "username"},
        )
        records = list(export.get_queryset())
        self.assertLess(records[0].username, records[-1].username)
