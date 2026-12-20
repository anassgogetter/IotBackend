"""Authentication, client administration and problem acknowledgments."""

from django.contrib.auth import authenticate, get_user_model
from django.contrib.auth.models import Group
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError, transaction
from django.db.models.deletion import ProtectedError
from rest_framework import generics, serializers, status
from rest_framework.authentication import SessionAuthentication, TokenAuthentication
from rest_framework.authtoken.models import Token
from rest_framework.decorators import api_view, authentication_classes, permission_classes
from rest_framework.permissions import AllowAny, BasePermission, IsAuthenticated
from rest_framework.response import Response

from .models import AccuseReception, OperatorAssignment


User = get_user_model()
ADMIN_CLIENT_GROUP = "AdminClient"
OPERATOR_GROUP = "Operateur"


def account_role(user):
    """Return the application's role, including ownership and activation checks."""
    if not user.is_authenticated or not user.is_active:
        return None
    if user.is_superuser:
        return "dev"
    if user.is_staff:
        return None
    if user.groups.filter(name=ADMIN_CLIENT_GROUP).exists():
        return "adminclient"
    if user.groups.filter(name=OPERATOR_GROUP).exists():
        assigned = OperatorAssignment.objects.filter(
            operator=user,
            admin_client__is_active=True,
            admin_client__is_superuser=False,
            admin_client__is_staff=False,
            admin_client__groups__name=ADMIN_CLIENT_GROUP,
        ).exists()
        if assigned:
            return "operateur"
    return None


class IsDeveloper(BasePermission):
    def has_permission(self, request, view):
        return account_role(request.user) == "dev"


class IsAdministrator(BasePermission):
    def has_permission(self, request, view):
        return account_role(request.user) == "adminclient"


class IsOperator(BasePermission):
    def has_permission(self, request, view):
        return account_role(request.user) == "operateur"


class IsClientAccount(BasePermission):
    def has_permission(self, request, view):
        return account_role(request.user) in ("adminclient", "operateur")


class LoginSerializer(serializers.Serializer):
    email = serializers.EmailField()
    password = serializers.CharField(write_only=True, trim_whitespace=False)


class AccountSerializer(serializers.ModelSerializer):
    role = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = ("id", "email", "first_name", "last_name", "role", "is_active")
        read_only_fields = ("id", "role")

    def get_role(self, obj):
        if obj.is_superuser:
            return "dev"
        if obj.groups.filter(name=ADMIN_CLIENT_GROUP).exists():
            return "adminclient"
        if obj.groups.filter(name=OPERATOR_GROUP).exists():
            return "operateur"
        return None


def validated_account_email(value, instance=None):
    email = value.lower()
    matches = User.objects.filter(email__iexact=email)
    usernames = User.objects.filter(username__iexact=email)
    if instance:
        matches = matches.exclude(pk=instance.pk)
        usernames = usernames.exclude(pk=instance.pk)
    if matches.exists() or usernames.exists():
        raise serializers.ValidationError("Cette adresse e-mail est déjà utilisée.")
    return email


def update_account(instance, validated_data):
    password = validated_data.pop("password", None)
    email = validated_data.get("email", instance.email)
    email_changed = email != instance.email
    try:
        with transaction.atomic():
            updated_fields = list(validated_data)
            for field, value in validated_data.items():
                setattr(instance, field, value)
            if email_changed:
                instance.username = email
                updated_fields.append("username")
            if password is not None:
                instance.set_password(password)
                updated_fields.append("password")
            if updated_fields:
                instance.save(update_fields=updated_fields)
            if email_changed or password is not None or not instance.is_active:
                Token.objects.filter(user=instance).delete()
    except IntegrityError as exc:
        raise serializers.ValidationError({"email": "Cette adresse e-mail est déjà utilisée."}) from exc
    return instance


class ManagedAccountSerializer(AccountSerializer):
    # The normalized email is also the account's unique Django username.
    email = serializers.EmailField(max_length=150)
    password = serializers.CharField(write_only=True, required=False, trim_whitespace=False)

    class Meta(AccountSerializer.Meta):
        fields = AccountSerializer.Meta.fields + ("password",)

    def validate_email(self, value):
        return validated_account_email(value, self.instance)

    def validate(self, attrs):
        password = attrs.get("password")
        if self.instance is None and password is None:
            raise serializers.ValidationError({"password": "Ce champ est obligatoire."})
        if password is not None:
            try:
                validate_password(password, self.instance)
            except DjangoValidationError as exc:
                raise serializers.ValidationError({"password": exc.messages}) from exc
        return attrs

    def create(self, validated_data):
        password = validated_data.pop("password")
        try:
            with transaction.atomic():
                group = Group.objects.get(name=self.group_name)
                user = User.objects.create_user(
                    username=validated_data["email"],
                    password=password,
                    **validated_data,
                )
                user.groups.add(group)
        except IntegrityError as exc:
            raise serializers.ValidationError({"email": "Cette adresse e-mail est déjà utilisée."}) from exc
        return user

    def update(self, instance, validated_data):
        return update_account(instance, validated_data)


class ProfileUpdateSerializer(serializers.ModelSerializer):
    email = serializers.EmailField(max_length=150, required=False)
    current_password = serializers.CharField(write_only=True, required=False, trim_whitespace=False)

    class Meta:
        model = User
        fields = ("email", "first_name", "last_name", "current_password")

    def validate_email(self, value):
        return validated_account_email(value, self.instance)

    def validate(self, attrs):
        if "email" in attrs and attrs["email"] != self.instance.email:
            if not self.instance.check_password(attrs.get("current_password", "")):
                raise serializers.ValidationError({"current_password": "Mot de passe actuel incorrect."})
        return attrs

    def update(self, instance, validated_data):
        validated_data.pop("current_password", None)
        return update_account(instance, validated_data)


class PasswordChangeSerializer(serializers.Serializer):
    current_password = serializers.CharField(write_only=True, trim_whitespace=False)
    new_password = serializers.CharField(write_only=True, trim_whitespace=False)

    def validate(self, attrs):
        user = self.context["request"].user
        if not user.check_password(attrs["current_password"]):
            raise serializers.ValidationError({"current_password": "Mot de passe actuel incorrect."})
        try:
            validate_password(attrs["new_password"], user)
        except DjangoValidationError as exc:
            raise serializers.ValidationError({"new_password": exc.messages}) from exc
        return attrs

class AdminClientSerializer(ManagedAccountSerializer):
    group_name = ADMIN_CLIENT_GROUP


class OperatorSerializer(ManagedAccountSerializer):
    group_name = OPERATOR_GROUP

    def create(self, validated_data):
        with transaction.atomic():
            operator = super().create(validated_data)
            OperatorAssignment.objects.create(
                operator=operator, admin_client=self.context["request"].user,
            )
        return operator


class AccuseReceptionSerializer(serializers.ModelSerializer):
    operator_email = serializers.EmailField(source="operator.email", read_only=True)

    class Meta:
        model = AccuseReception
        fields = ("id", "operator", "operator_email", "title", "message", "created_at")
        read_only_fields = ("id", "operator", "operator_email", "created_at")


@api_view(["POST"])
@authentication_classes([])
@permission_classes([AllowAny])
def login(request):
    credentials = LoginSerializer(data=request.data)
    credentials.is_valid(raise_exception=True)
    data = credentials.validated_data
    usernames = list(
        User.objects.filter(email__iexact=data["email"])
        .values_list("username", flat=True)[:2]
    )
    # Reject ambiguous emails and use Django's password verification.
    username = usernames[0] if len(usernames) == 1 else ""
    user = authenticate(request=request, username=username, password=data["password"])
    if user is None or account_role(user) not in ("adminclient", "operateur"):
        return Response({"detail": "Identifiants invalides."}, status=status.HTTP_401_UNAUTHORIZED)
    token, _ = Token.objects.get_or_create(user=user)
    return Response({"token": token.key, "user": AccountSerializer(user).data})


@api_view(["POST"])
@authentication_classes([TokenAuthentication])
@permission_classes([IsAuthenticated])
def logout(request):
    request.auth.delete()
    return Response(status=status.HTTP_204_NO_CONTENT)


@api_view(["GET", "PATCH"])
@authentication_classes([TokenAuthentication])
@permission_classes([IsClientAccount])
def profile(request):
    user = request.user
    if request.method == "PATCH":
        serializer = ProfileUpdateSerializer(user, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
    return Response(AccountSerializer(user).data)


@api_view(["POST"])
@authentication_classes([TokenAuthentication])
@permission_classes([IsClientAccount])
def change_password(request):
    serializer = PasswordChangeSerializer(data=request.data, context={"request": request})
    serializer.is_valid(raise_exception=True)
    update_account(request.user, {"password": serializer.validated_data["new_password"]})
    return Response(status=status.HTTP_204_NO_CONTENT)

class ProtectedAccountDeletion:
    def destroy(self, request, *args, **kwargs):
        instance = self.get_object()
        try:
            self.perform_destroy(instance)
        except ProtectedError:
            return Response(
                {"detail": "Ce compte possède un historique ou des opérateurs. Désactivez-le pour conserver ces données."},
                status=status.HTTP_409_CONFLICT,
            )
        return Response(status=status.HTTP_204_NO_CONTENT)


class AdminClientAccounts:
    # The developer authenticates through Django's /admin/ session.
    authentication_classes = (SessionAuthentication,)
    permission_classes = (IsDeveloper,)
    serializer_class = AdminClientSerializer

    def get_queryset(self):
        return User.objects.filter(
            groups__name=ADMIN_CLIENT_GROUP, is_superuser=False, is_staff=False,
        ).order_by("id")


class AdminClientListCreate(AdminClientAccounts, generics.ListCreateAPIView):
    pass


class AdminClientDetail(ProtectedAccountDeletion, AdminClientAccounts, generics.RetrieveUpdateDestroyAPIView):
    pass


class OperatorAccounts:
    authentication_classes = (TokenAuthentication,)
    permission_classes = (IsAdministrator,)
    serializer_class = OperatorSerializer

    def get_queryset(self):
        return User.objects.filter(
            operator_assignment__admin_client=self.request.user,
            groups__name=OPERATOR_GROUP,
            is_superuser=False,
            is_staff=False,
        ).order_by("id")


class OperatorListCreate(OperatorAccounts, generics.ListCreateAPIView):
    pass


class OperatorDetail(ProtectedAccountDeletion, OperatorAccounts, generics.RetrieveUpdateDestroyAPIView):
    pass


class AccuseReceptionAccess:
    authentication_classes = (TokenAuthentication,)
    permission_classes = (IsClientAccount,)
    serializer_class = AccuseReceptionSerializer

    def get_queryset(self):
        rows = AccuseReception.objects.select_related("operator")
        if account_role(self.request.user) == "adminclient":
            return rows.filter(operator__operator_assignment__admin_client=self.request.user)
        return rows.filter(operator=self.request.user)


class AccuseReceptionListCreate(AccuseReceptionAccess, generics.ListCreateAPIView):
    def get_permissions(self):
        if self.request.method == "POST":
            return [IsOperator()]
        return super().get_permissions()

    def perform_create(self, serializer):
        # The authenticated operator determines the foreign key, never the request body.
        serializer.save(operator=self.request.user)


class AccuseReceptionDetail(AccuseReceptionAccess, generics.RetrieveAPIView):
    pass
