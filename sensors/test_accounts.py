from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.test import TestCase
from rest_framework.authtoken.models import Token
from rest_framework.test import APIClient

from .accounts_api import ADMIN_CLIENT_GROUP, OPERATOR_GROUP
from .models import AccuseReception, OperatorAssignment


User = get_user_model()


class AccountAPITests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.developer = User.objects.create_superuser(
            username="Admin", email="dev@example.com", password="developer-test-password",
        )
        cls.admin = User.objects.create_user(
            username="client@example.com", email="client@example.com", password="client-test-password",
        )
        cls.other_admin = User.objects.create_user(
            username="other-client@example.com", email="other-client@example.com", password="other-client-password",
        )
        group = Group.objects.get(name=ADMIN_CLIENT_GROUP)
        cls.admin.groups.add(group)
        cls.other_admin.groups.add(group)

        cls.operator = User.objects.create_user(
            username="operator@example.com", email="operator@example.com", password="operator-test-password",
        )
        cls.other_operator = User.objects.create_user(
            username="other-operator@example.com", email="other-operator@example.com", password="other-operator-password",
        )
        operator_group = Group.objects.get(name=OPERATOR_GROUP)
        cls.operator.groups.add(operator_group)
        cls.other_operator.groups.add(operator_group)
        OperatorAssignment.objects.create(operator=cls.operator, admin_client=cls.admin)
        OperatorAssignment.objects.create(operator=cls.other_operator, admin_client=cls.other_admin)

    def login(self, email, password):
        client = APIClient()
        response = client.post("/api/auth/login/", {"email": email, "password": password}, format="json")
        self.assertEqual(response.status_code, 200)
        return response.json()

    def authorized(self, user):
        token, _ = Token.objects.get_or_create(user=user)
        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION=f"Token {token.key}")
        return client

    def test_developer_manages_client_admins_using_django_session(self):
        developer = APIClient()
        developer.force_login(self.developer)
        self.assertEqual(APIClient().get("/api/dev/adminclients/").status_code, 403)
        self.assertEqual(self.authorized(self.admin).get("/api/dev/adminclients/").status_code, 403)
        self.assertEqual(self.authorized(self.developer).get("/api/admin/operateurs/").status_code, 403)

        response = developer.post("/api/dev/adminclients/", {
            "email": "new-client@example.com",
            "password": "new-client-test-password",
        }, format="json")
        self.assertEqual(response.status_code, 201)
        data = response.json()
        self.assertEqual(data["role"], "adminclient")
        self.assertNotIn("password", data)
        new_client = User.objects.get(pk=data["id"])
        self.assertFalse(new_client.is_superuser)
        self.assertFalse(new_client.is_staff)
        self.assertTrue(new_client.check_password("new-client-test-password"))
        self.assertEqual(self.login(new_client.email, "new-client-test-password")["user"]["role"], "adminclient")

        detail = f"/api/dev/adminclients/{new_client.pk}/"
        self.assertEqual(developer.get(detail).status_code, 200)
        self.assertEqual(developer.patch(detail, {"first_name": "Test"}, format="json").status_code, 200)
        self.assertEqual(developer.delete(detail).status_code, 204)
        self.assertFalse(User.objects.filter(pk=new_client.pk).exists())
        self.assertEqual(developer.delete(f"/api/dev/adminclients/{self.admin.pk}/").status_code, 409)

    def test_login_profile_and_logout(self):
        data = self.login("CLIENT@EXAMPLE.COM", "client-test-password")
        self.assertEqual(data["user"]["role"], "adminclient")
        self.assertNotIn("password", data["user"])
        operator_data = self.login("operator@example.com", "operator-test-password")
        self.assertEqual(operator_data["user"]["role"], "operateur")

        client = APIClient()
        for email, password in (
            ("client@example.com", "wrong"),
            ("dev@example.com", "developer-test-password"),
        ):
            self.assertEqual(client.post("/api/auth/login/", {
                "email": email, "password": password,
            }, format="json").status_code, 401)

        client.credentials(HTTP_AUTHORIZATION=f"Token {data['token']}")
        self.assertEqual(client.get("/api/auth/me/").json()["email"], self.admin.email)
        self.assertEqual(client.post("/api/auth/logout/").status_code, 204)
        self.assertEqual(client.get("/api/auth/me/").status_code, 401)

    def test_admin_crud_is_tenant_scoped(self):
        admin = self.authorized(self.admin)
        operator = self.authorized(self.operator)
        self.assertEqual(APIClient().get("/api/admin/operateurs/").status_code, 401)
        self.assertEqual(operator.get("/api/admin/operateurs/").status_code, 403)
        self.assertEqual(
            [item["id"] for item in admin.get("/api/admin/operateurs/").json()],
            [self.operator.pk],
        )
        foreign_detail = f"/api/admin/operateurs/{self.other_operator.pk}/"
        self.assertEqual(admin.get(foreign_detail).status_code, 404)
        self.assertEqual(admin.patch(foreign_detail, {"first_name": "Other"}, format="json").status_code, 404)
        self.assertEqual(admin.delete(foreign_detail).status_code, 404)
        self.assertEqual(admin.get(f"/api/admin/operateurs/{self.admin.pk}/").status_code, 404)

        result = admin.post("/api/admin/operateurs/", {
            "email": "New@Example.com", "password": "new-test-password",
            "first_name": "New", "is_superuser": True,
            "admin_client": self.other_admin.pk,
        }, format="json")
        self.assertEqual(result.status_code, 201)
        new = User.objects.get(pk=result.json()["id"])
        self.assertEqual(new.email, "new@example.com")
        self.assertEqual(new.operator_assignment.admin_client_id, self.admin.pk)
        self.assertTrue(new.check_password("new-test-password"))
        self.assertFalse(new.is_staff)
        self.assertFalse(new.is_superuser)
        self.assertEqual(result.json()["role"], "operateur")
        self.assertNotIn("password", result.json())

        duplicate = admin.post("/api/admin/operateurs/", {
            "email": "CLIENT@example.com", "password": "duplicate-password",
        }, format="json")
        self.assertEqual(duplicate.status_code, 400)

        detail = f"/api/admin/operateurs/{new.pk}/"
        self.assertEqual(admin.get(detail).status_code, 200)
        Token.objects.create(user=new)
        update = admin.patch(detail, {"email": "updated@example.com", "password": "updated-password"}, format="json")
        self.assertEqual(update.status_code, 200)
        new.refresh_from_db()
        self.assertEqual(new.email, "updated@example.com")
        self.assertTrue(new.check_password("updated-password"))
        self.assertFalse(Token.objects.filter(user=new).exists())
        self.assertEqual(admin.delete(detail).status_code, 204)
        self.assertFalse(User.objects.filter(pk=new.pk).exists())

    def test_acknowledgment_roles_and_owner_isolation(self):
        admin = self.authorized(self.admin)
        operator = self.authorized(self.operator)
        other_admin = self.authorized(self.other_admin)
        other_operator = self.authorized(self.other_operator)
        payload = {"title": "Capteur en panne", "message": "La dernière mesure est indisponible."}
        self.assertEqual(APIClient().post("/api/accuses/", payload, format="json").status_code, 401)
        self.assertEqual(admin.post("/api/accuses/", payload, format="json").status_code, 403)

        response = operator.post("/api/accuses/", {**payload, "operator": self.other_operator.pk}, format="json")
        self.assertEqual(response.status_code, 201)
        record = AccuseReception.objects.get(pk=response.json()["id"])
        self.assertEqual(record.operator_id, self.operator.pk)
        self.assertEqual(record.title, payload["title"])
        self.assertEqual(record.message, payload["message"])
        self.assertEqual(admin.get("/api/accuses/").json()[0]["operator_email"], self.operator.email)
        self.assertEqual(operator.get("/api/accuses/").json()[0]["id"], record.pk)
        self.assertEqual(other_admin.get("/api/accuses/").json(), [])
        self.assertEqual(other_operator.get("/api/accuses/").json(), [])

        detail = f"/api/accuses/{record.pk}/"
        self.assertEqual(admin.get(detail).status_code, 200)
        self.assertEqual(operator.get(detail).status_code, 200)
        self.assertEqual(other_admin.get(detail).status_code, 404)
        self.assertEqual(other_operator.get(detail).status_code, 404)
        self.assertEqual(operator.patch(detail, {"title": "changed"}, format="json").status_code, 405)
        self.assertEqual(operator.post("/api/accuses/", {"title": "", "message": ""}, format="json").status_code, 400)

        account = f"/api/admin/operateurs/{self.operator.pk}/"
        self.assertEqual(admin.delete(account).status_code, 409)
        self.assertEqual(admin.patch(account, {"is_active": False}, format="json").status_code, 200)
        self.assertTrue(AccuseReception.objects.filter(pk=record.pk).exists())
        self.assertEqual(operator.post("/api/accuses/", payload, format="json").status_code, 401)

    def test_profile_update_and_password_change(self):
        operator = self.authorized(self.operator)
        updated = operator.patch("/api/auth/me/", {
            "first_name": "Updated", "is_superuser": True,
        }, format="json")
        self.assertEqual(updated.status_code, 200)
        self.assertEqual(updated.json()["first_name"], "Updated")
        self.operator.refresh_from_db()
        self.assertFalse(self.operator.is_superuser)

        self.assertEqual(operator.patch("/api/auth/me/", {
            "email": "new-operator@example.com",
        }, format="json").status_code, 400)
        changed = operator.patch("/api/auth/me/", {
            "email": "new-operator@example.com",
            "current_password": "operator-test-password",
        }, format="json")
        self.assertEqual(changed.status_code, 200)
        self.assertEqual(changed.json()["email"], "new-operator@example.com")
        self.assertEqual(operator.get("/api/auth/me/").status_code, 401)

        operator = APIClient()
        token = self.login("new-operator@example.com", "operator-test-password")["token"]
        operator.credentials(HTTP_AUTHORIZATION=f"Token {token}")
        self.assertEqual(operator.post("/api/auth/change-password/", {
            "current_password": "bad", "new_password": "new-test-password",
        }, format="json").status_code, 400)
        response = operator.post("/api/auth/change-password/", {
            "current_password": "operator-test-password", "new_password": "new-test-password",
        }, format="json")
        self.assertEqual(response.status_code, 204)
        self.assertEqual(operator.get("/api/auth/me/").status_code, 401)
        self.assertEqual(self.login("new-operator@example.com", "new-test-password")["user"]["role"], "operateur")


    def test_disabled_admin_client_blocks_its_operators(self):
        operator = self.authorized(self.operator)
        developer = APIClient()
        developer.force_login(self.developer)
        response = developer.patch(
            f"/api/dev/adminclients/{self.admin.pk}/", {"is_active": False}, format="json",
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(operator.get("/api/auth/me/").status_code, 403)
        self.assertEqual(APIClient().post("/api/auth/login/", {
            "email": self.operator.email, "password": "operator-test-password",
        }, format="json").status_code, 401)
        self.assertEqual(self.authorized(self.other_operator).get("/api/auth/me/").status_code, 200)
