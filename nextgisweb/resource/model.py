from collections.abc import Callable, Generator, Iterator, Mapping
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import datetime
from functools import cache
from logging import DEBUG
from typing import (
    TYPE_CHECKING,
    Annotated,
    Any,
    ClassVar,
    Literal,
    NamedTuple,
    Self,
    cast,
    overload,
)

import sqlalchemy as sa
import sqlalchemy.orm as orm
from msgspec import UNSET, Meta, Struct, UnsetType
from sqlalchemy import event, func, text
from sqlalchemy.exc import InvalidRequestError
from sqlalchemy.orm import Mapped, mapped_column
from zope.event import notify

from nextgisweb.env import Base, DBSession, gettext, gettextf, inject
from nextgisweb.env.package import pkginfo
from nextgisweb.lib.apitype import Gap
from nextgisweb.lib.datetime import utcnow_naive
from nextgisweb.lib.i18n import TrStr
from nextgisweb.lib.logging import logger
from nextgisweb.lib.registry import DictRegistry
from nextgisweb.lib.safehtml import sanitize

from nextgisweb.auth import Group, OnFindReferencesData, Principal, User
from nextgisweb.core import CoreComponent
from nextgisweb.core.exception import ForbiddenError, ValidationError
from nextgisweb.jsrealm import TSExport, icon

from . import category
from .exception import DisplayNameNotUnique, HierarchyError
from .interface import IResourceAdapter, IResourceBaseMeta, interface_registry
from .permission import Permission, Requirement, Requirements
from .sattribute import ResourceRef, SColumn, SRelationship, SResource
from .scope import DataScope, ResourceScope, Scope
from .serialize import CRUTypes, SAttribute, Serializer

ResourceID = Annotated[int, Meta(ge=0, description="Resource ID")]

if TYPE_CHECKING:
    ResourceCls = str
    ResourceInterfaceIdentity = str
    ResourceScopeIdentity = str
else:
    ResourceCls = Annotated[
        Gap("ResourceCls", str),
        TSExport("ResourceCls"),
    ]
    ResourceInterfaceIdentity = Annotated[
        Gap("ResourceInterfaceIdentity", str),
        TSExport("ResourceInterface"),
    ]
    ResourceScopeIdentity = Annotated[
        Gap("ResourceScopeIdentity", str),
        TSExport("ResourceScope"),
    ]


Base.depends_on("auth")

resource_registry = DictRegistry[type["Resource"]]()


class ResourceMeta(orm.DeclarativeMeta):
    def __new__(cls, name: str, bases: tuple[type, ...], nspc: dict[str, Any]) -> ResourceMeta:
        if not Base.is_abstract(nspc):
            identity = nspc["identity"]

            if bases == (Base,):
                # Resource class itself
                bres = None
            else:
                # First non-abstract Resource base class
                for base in bases:
                    if issubclass(base, Resource) and not Base.is_abstract(base):
                        bres = base
                        break
                else:
                    raise TypeError(f"No Resource base class found for {name}")

            nspc.setdefault("__tablename__", identity)

            if (id_column := nspc.get("id")) is None:
                assert bres is not None
                id_column = bres.id_column()
                # Place at the beginning for reasonable column order
                nspc = {"id": id_column, **nspc}

            margs = nspc["__mapper_args__"] = nspc.get("__mapper_args__", {})
            margs.setdefault("polymorphic_identity", identity)
            if "inherit_condition" not in margs and bres:
                margs["inherit_condition"] = id_column == bres.id

        return super().__new__(cls, name, bases, nspc)


ResourceScopeType = tuple[type[Scope], ...] | type[Scope]


class PermissionSets(NamedTuple):
    allow: set[Permission]
    deny: set[Permission]
    mask: set[Permission]


class Resource(Base, metaclass=ResourceMeta):
    identity: ClassVar[str] = "resource"

    cls_display_name: ClassVar[TrStr] = gettext("Resource")
    """Display name of the resource class."""

    cls_icon: ClassVar[str] = icon("resource/resource")
    """Icon identifier for the resource class."""

    cls_category: ClassVar[type[category.ResourceCategory]] = category.MiscellaneousCategory
    """Category of the resource, used to organize resources in the UI. If not specified in a
    subclass, the value is calculated based on the class identity and scope."""

    cls_order: ClassVar[int] = 100
    """Order of the resource in the UI. Lower values are displayed first."""

    scope: ClassVar[Mapping[str, type[Scope]]] = {ResourceScope.identity: ResourceScope}
    """Mapping of scope identities to corresponding Scope classes. Automatically populated for
    subclasses by combining scopes defined in the class hierarchy with the subclass's `__scope__`
    attribute."""

    id: Mapped[int] = mapped_column(sa.Integer, primary_key=True)
    cls: Mapped[str] = mapped_column(sa.Unicode)

    parent_id: Mapped[int | None] = mapped_column(sa.ForeignKey("resource.id"))

    keyname: Mapped[str | None] = mapped_column(sa.Unicode, unique=True)
    display_name: Mapped[str] = mapped_column(sa.Unicode)
    creation_date: Mapped[datetime] = mapped_column(sa.TIMESTAMP, default=utcnow_naive)

    owner_user_id: Mapped[int] = mapped_column(sa.ForeignKey(User.id))

    description: Mapped[str | None] = mapped_column(sa.Unicode)

    __mapper_args__ = {"polymorphic_on": cls}
    __table_args__ = (
        sa.CheckConstraint("parent_id IS NOT NULL OR id = 0"),
        sa.UniqueConstraint(
            parent_id,
            display_name,
            deferrable=True,
            initially="DEFERRED",
            name="resource_parent_id_display_name_key",
        ),
    )

    parent: Mapped["Resource | None"] = orm.relationship(
        remote_side=[id],
        back_populates="children",
    )

    children: Mapped[list["Resource"]] = orm.relationship(
        remote_side=[parent_id],
        order_by=display_name,
        back_populates="parent",
    )

    owner_user: Mapped[User] = orm.relationship()

    acl: Mapped[list["ResourceACLRule"]] = orm.relationship(
        cascade="all,delete-orphan",
        back_populates="resource",
    )

    def __init_subclass__(cls, **kwargs) -> None:
        super().__init_subclass__(**kwargs)

        if not cls.__dict__.get("__abstract__", False):
            cls._set_scope()
            cls._set_cls_category()
            resource_registry.register(cls)

            if "cls_icon" not in cls.__dict__:
                cident = pkginfo.component_by_module(cls.__module__, required=True)
                cdir = pkginfo.comp_path(cident)
                ipth = f"resource/{cls.identity}"
                isvg = cdir.joinpath("icon", ipth).with_suffix(".svg")
                if isvg.is_file():
                    cls.cls_icon = icon(ipth, cident=cident)
                else:
                    logger.warning(f"No icon for {cls.__name__} ({cls.identity})")

    def __str__(self) -> str:
        return self.display_name

    @classmethod
    def id_column(cls) -> sa.Column:
        """Constructs new 'id' column with a foreign key to cls.id"""

        return sa.Column("id", sa.ForeignKey(cls.id), primary_key=True)

    @classmethod
    def check_parent(cls, parent: "Resource") -> bool:
        """Can this resource be child for parent?"""
        return False

    def check_child(self, child: "Resource") -> bool:
        """Can this resource be parent for child?"""
        return True

    @classmethod
    def implemented_interfaces(cls) -> list[IResourceBaseMeta]:
        """list resource interfaces implemented by class"""
        return [
            i
            for i in interface_registry
            if (i.implementedBy(cls) or IResourceAdapter((i, cls), None))
        ]

    def lookup_interface(self, iface: IResourceBaseMeta) -> Resource | None:
        """Get resource interface implementation"""
        if iface.providedBy(self):
            return self

        if adapter := IResourceAdapter((iface, self.__class__), None):
            result = adapter(self)
            assert iface.providedBy(result)
            return result

        return None

    def provided_interfaces(self) -> list[IResourceBaseMeta]:
        """list resource interfaces provided by instance"""
        return [i for i in interface_registry if self.lookup_interface(i)]

    @property
    def parents(self) -> Iterator[Resource]:
        """list of all parents from root to current parent"""
        result = []
        current = self
        while current.parent:
            current = current.parent
            result.append(current)

        return reversed(result)

    def ensure_id(self) -> int:
        """Return existing resource ID or generate one for new object

        If the resource does not have a persistent ID, this method will generate
        one using the database sequence and assign it to the resource. The
        resource must be pending in a Session."""

        existing_id = cast(int | None, self.id)
        if existing_id is not None:
            return existing_id

        insp = sa.inspect(self, raiseerr=True)
        if (session := insp.session) is None:
            raise InvalidRequestError(f"{type(self).__name__} is not attached to a Session")

        if not insp.pending:
            raise InvalidRequestError("Resource must be pending to get a new persistent ID")

        sql = sa.text("SELECT nextval(pg_get_serial_sequence('resource', 'id'))")
        self.id = session.connection().scalar(sql)

        return self.id

    @overload
    def ensure_parent(self) -> "Resource":
        """Ensure the resource has a parent and return it."""

    @overload
    def ensure_parent[P: Resource](self, t: type[P], /) -> P:
        """Ensure the resource has a parent of the specified type and return it."""

    def ensure_parent(self, t: type["Resource"] | None = None, /) -> "Resource":
        if (result := self.parent) is None:
            raise TypeError("Resource must have a parent")
        assert t is None or isinstance(result, t)
        return result

    def icon(self) -> str:
        return self.cls_icon

    # Permissions

    @classmethod
    @cache
    def class_permissions(cls) -> frozenset[Permission]:
        """Permissions applicable to this resource class"""

        assert issubclass(cls, Resource) and cls is not Resource

        result = frozenset(perm for scope in cls.scope.values() for perm in scope.permissions)
        if logger.isEnabledFor(DEBUG):
            logger.debug(
                "%s class permissions: %s",
                cls.__name__,
                ",".join(str(p) for p in result),
            )

        return result

    @classmethod
    @cache
    def class_requirements(cls) -> tuple[Requirement, ...]:
        assert issubclass(cls, Resource) and cls is not Resource

        requirements = Requirements()
        for scope in cls.scope.values():
            for req in scope.requirements:
                if req.cls is None or issubclass(cls, req.cls):
                    requirements.add(req)

        result = tuple(requirements)

        if logger.isEnabledFor(DEBUG):
            for req in result:
                logger.debug(
                    "%s -> %s REQUIRES %s ON %s%s",
                    cls.__name__,
                    req.dst,
                    req.src,
                    req.attr or "self",
                    "" if not req.attr or not req.attr_empty else " IF SET",
                )

        return result

    def permission_sets(self, user: User) -> PermissionSets:
        class_permissions = self.class_permissions()

        if user.superuser:
            return PermissionSets(allow=set(class_permissions), deny=set(), mask=set())

        allow = set()
        deny = set()
        mask = set()

        for res in tuple(self.parents) + (self,):
            rules = filter(
                lambda rule: (
                    (rule.propagate or res == self)
                    and rule.cmp_identity(self.identity)
                    and rule.cmp_user(user)
                ),
                res.acl,
            )

            for rule in rules:
                for perm in class_permissions:
                    if rule.cmp_permission(perm):
                        if rule.action == "allow":
                            allow.add(perm)
                        elif rule.action == "deny":
                            deny.add(perm)

        for req in self.class_requirements():
            if req.attr is None:
                has_req = req.src in allow and req.src not in deny and req.src not in mask
            else:
                attrval = getattr(self, req.attr)

                if attrval is None:
                    has_req = req.attr_empty is True
                else:
                    has_req = attrval.has_permission(req.src, user)

            if not has_req:
                mask.add(req.dst)

        return PermissionSets(allow=allow, deny=deny, mask=mask)

    _permissions_memo: ClassVar[ContextVar[dict[tuple[int, int], set[Permission]] | None]] = (
        ContextVar("ngw_resource_permissions_memo", default=None)
    )

    @classmethod
    @contextmanager
    def permissions_memo(cls) -> Generator[None]:
        token = cls._permissions_memo.set({})
        try:
            yield
        finally:
            cls._permissions_memo.reset(token)

    def permissions(self, user: User) -> set[Permission]:
        memo = self._permissions_memo.get()
        key = None
        if memo is not None:
            key = (self.id, user.id)
            cached = memo.get(key)
            if cached is not None:
                return cached

        sets = self.permission_sets(user)

        event = OnResourcePermissions(self, user, sets)
        notify(event)
        sets = event.permissions

        result = sets.allow - sets.mask - sets.deny
        if memo is not None and key is not None:
            memo[key] = result
        return result

    def has_permission(self, permission: Permission, user: User) -> bool:
        return permission in self.permissions(user)

    @inject()
    def has_export_permission(self, user: User, *, core: CoreComponent = inject.arg()) -> bool:
        try:
            value = core.settings_get("resource", "resource_export")
        except KeyError:
            value = "data_read"

        if value == "administrators":
            return user.is_administrator

        if value == "data_write":
            permission = DataScope.write
        else:
            permission = DataScope.read

        return self.has_permission(permission, user)

    # Data validation

    @orm.validates("parent")
    def _validate_parent(self, key: str, value: Resource) -> Resource:
        """Test for closed loops in hierarchy"""

        with DBSession.no_autoflush:
            if value is not None:
                if self == value or self in value.parents:
                    raise HierarchyError(gettext("Resource can not be a parent himself."))

        return value

    @orm.validates("keyname")
    def _validate_keyname(self, key: str, value: str) -> str:
        """Test for key uniqueness"""

        with DBSession.no_autoflush:
            if (
                value is not None
                and Resource.filter(Resource.keyname == value, Resource.id != self.id).first()
            ):
                raise ValidationError(gettext("Resource keyname is not unique."))

        return value

    @orm.validates("owner_user")
    def _validate_owner_user(self, key: str, value: User) -> User:
        with DBSession.no_autoflush:
            if value.system and value.keyname != "guest":
                raise ValidationError("System user cannot be a resource owner.")

        return value

    # Preview

    @classmethod
    def check_social_editable(cls) -> bool:
        """Can this resource social settings be editable?"""
        return False

    # Suggest display name

    def suggest_display_name(self, tr: Callable[[Any], str]) -> str | None:
        def _query(*args: Any) -> orm.Query:
            q = DBSession.query(*args)
            if self.parent and self.parent.id is not None:
                q = q.filter(Resource.parent_id == self.parent.id)
            return q

        def _candidates() -> Iterator[str]:
            if self.identity.endswith("_style"):
                q = _query(func.count(Resource.id))
                if q.scalar() == 0:
                    yield tr(gettext("Default style"))

            yield tr(self.cls_display_name)

            q = _query(func.count(Resource.id)).filter(Resource.cls == self.cls)
            yield tr(self.cls_display_name) + " " + str(q.scalar() + 1)

        for c in _candidates():
            q = _query(Resource.id).filter(Resource.display_name == c)
            if not q.scalar():
                return c

    # Internals

    @classmethod
    def _set_scope(cls) -> None:
        scopes: dict[str, type[Scope]] = {}

        for base in cls.__bases__:
            if (base_scope := getattr(base, "scope", None)) is not None:
                scopes.update(base_scope)

        if (decl_scope := cls.__dict__.get("__scope__")) is not None:
            for scope in (
                (decl_scope,)
                if isinstance(decl_scope, type) and issubclass(decl_scope, Scope)
                else decl_scope
            ):
                assert issubclass(scope, Scope)
                scopes[scope.identity] = scope

        cls.scope = scopes

    @classmethod
    def _set_cls_category(cls) -> None:
        if "cls_category" in cls.__dict__:
            return

        identity = cls.identity
        category_auto: type[category.ResourceCategory] | None = None
        if identity.endswith("_connection"):
            category_auto = category.ExternalConnectionsCategory
        elif identity.endswith("_service"):
            category_auto = category.MapsAndServicesCategory
        elif identity.endswith(("_layer", "_style")):
            category_auto = category.LayersAndStylesCategory
        elif any(issubclass(s, DataScope) for s in cls.scope.values()):
            category_auto = category.LayersAndStylesCategory

        if category_auto:
            cls.cls_category = category_auto


# # Register Resource explicitly, since __init_subclass__ is not called for the class itself.
resource_registry.register(Resource)


@event.listens_for(Resource, "after_delete", propagate=True)
def resource_after_delete(mapper: orm.Mapper, connection: sa.Connection, target: Resource) -> None:
    # fmt: off
    connection.execute(text("""
        INSERT INTO core_storage_stat_delta (
            tstamp, component, kind_of_data,
            resource_id, value_data_volume
        )
        SELECT
            :timestamp, component, kind_of_data,
            :resource_id, -SUM(value_data_volume)
        FROM (
            SELECT component, kind_of_data, resource_id, value_data_volume
            FROM core_storage_stat_dimension
            UNION ALL
            SELECT component, kind_of_data, resource_id, value_data_volume
            FROM core_storage_stat_delta
        ) t
        WHERE resource_id = :resource_id
        GROUP BY component, kind_of_data
    """), {"timestamp": utcnow_naive(), "resource_id": target.id})
    # fmt: on


ResourceScope.read.require(
    ResourceScope.read,
    attr="parent",
    attr_empty=True,
)


class OnResourcePermissions(Struct):
    resource: Resource
    user: User
    permissions: PermissionSets


class ResourceACLRule(Base):
    __tablename__ = "resource_acl_rule"

    resource_id: Mapped[int] = mapped_column(sa.ForeignKey(Resource.id), primary_key=True)
    principal_id: Mapped[int] = mapped_column(sa.ForeignKey(Principal.id), primary_key=True)

    identity: Mapped[str] = mapped_column(sa.Unicode, primary_key=True, default="")
    scope: Mapped[str] = mapped_column(sa.Unicode, primary_key=True, default="")
    permission: Mapped[str] = mapped_column(sa.Unicode, primary_key=True, default="")
    propagate: Mapped[bool] = mapped_column(sa.Boolean, primary_key=True, default=True)
    action: Mapped[str] = mapped_column(sa.Unicode, default=True)

    resource: Mapped[Resource] = orm.relationship(back_populates="acl")

    principal: Mapped[Principal] = orm.relationship(
        backref=orm.backref(
            "__resource_acl_rule",
            cascade="all,delete-orphan",
        ),
    )

    def cmp_user(self, user: User) -> bool:
        principal = self.principal
        return (isinstance(principal, User) and principal.compare(user)) or (
            isinstance(principal, Group) and principal.is_member(user)
        )

    def cmp_identity(self, identity: ResourceCls) -> bool:
        return (self.identity == "") or (self.identity == identity)

    def cmp_permission(self, permission: Permission) -> bool:
        pname = permission.name
        pscope = permission.scope.identity

        return (
            (self.scope == "" and self.permission == "")
            or (self.scope == pscope and self.permission == "")
            or (self.scope == pscope and self.permission == pname)
        )


class ClsAttr(SColumn["ResourceSerializer"]):
    ctypes = CRUTypes(ResourceCls, ResourceCls, UnsetType)

    def writeperm(self, srlzr: "ResourceSerializer") -> bool:
        return True

    def get(self, srlzr: "ResourceSerializer") -> ResourceCls:
        return super().get(srlzr)

    def set(
        self,
        srlzr: "ResourceSerializer",
        value: ResourceCls | UnsetType,
        *,
        create: bool,
    ) -> None:
        assert create and value is not UNSET
        assert srlzr.obj.cls == value


class IconAttr(SAttribute["ResourceSerializer"]):
    ctypes = CRUTypes(UnsetType, str, UnsetType)

    def writeperm(self, srlzr: "ResourceSerializer") -> bool:
        return False

    def get(self, srlzr: "ResourceSerializer") -> str:
        return srlzr.obj.icon()

    def set(self, srlzr: "ResourceSerializer", value: UnsetType, *, create: bool) -> None:
        assert False


class ParentAttr(SResource["ResourceSerializer"]):
    def setup_types(self) -> None:
        super().setup_types()
        # Only the root has an empty parent, thus it cannot be set empty
        self.types = CRUTypes(ResourceRef, self.types.read, ResourceRef)

    def writeperm(self, srlzr: "ResourceSerializer") -> bool:
        return True

    def set(self, srlzr: "ResourceSerializer", value: ResourceRef, *, create: bool) -> None:
        old_parent = srlzr.obj.parent
        super().set(srlzr, value, create=create)
        new_parent = srlzr.obj.parent

        if old_parent == new_parent:
            return

        if new_parent is None:
            raise ForbiddenError(gettext("Resource can not be without a parent."))

        if not srlzr.obj.has_permission(ResourceScope.create, srlzr.user):
            m = gettextf("You are not allowed to create or move a resource of type '{}' here.")
            raise ForbiddenError(m(srlzr.obj.cls))

        for parent in (old_parent, new_parent):
            if parent is not None and not parent.has_permission(
                ResourceScope.manage_children, srlzr.user
            ):
                raise ForbiddenError(
                    gettext("You are not allowed to manage children of resource with id = %d.")
                    % parent.id
                )

        from .event import OnChildClasses

        if not (
            srlzr.obj.check_parent(new_parent)
            and new_parent.check_child(srlzr.obj)
            and (OnChildClasses.apply(parent=new_parent, classes={srlzr.obj.__class__}))
        ):
            raise HierarchyError(
                gettext("Resource can not be a child of resource id = %d.") % new_parent.id
            )


class PrincipalRef(Struct, kw_only=True):
    id: int


class OwnerUserAttr(SRelationship["ResourceSerializer"]):
    def get(self, srlzr: "ResourceSerializer") -> PrincipalRef:
        return PrincipalRef(id=srlzr.obj.owner_user_id)

    def set(self, srlzr: "ResourceSerializer", value: PrincipalRef, *, create: bool) -> None:
        if not srlzr.user.is_administrator:
            raise ForbiddenError("Membership in group 'administrators' required!")
        super().set(srlzr, value, create=create)


REQUIRED_PERMISSIONS_FOR_ADMINISTATORS = [
    ResourceScope.read,
    ResourceScope.update,
    ResourceScope.change_permissions,
]


class ACLRule(Struct, kw_only=True):
    action: Annotated[Literal["allow", "deny"], TSExport("ACLRuleAction")]
    principal: PrincipalRef
    identity: ResourceCls | Literal[""]
    scope: str
    permission: str
    propagate: bool

    @classmethod
    def from_model(cls, obj: ResourceACLRule) -> Self:
        return cls(
            action=cast(Any, obj.action),
            principal=PrincipalRef(id=obj.principal_id),
            identity=obj.identity,
            scope=obj.scope,
            permission=obj.permission,
            propagate=obj.propagate,
        )


class ACLAttr(SAttribute["ResourceSerializer"]):
    def get(self, srlzr: "ResourceSerializer") -> list[ACLRule]:
        return [ACLRule.from_model(itm) for itm in srlzr.obj.acl]

    def set(self, srlzr: "ResourceSerializer", value: list[ACLRule], *, create: bool) -> None:
        for r in list(srlzr.obj.acl):
            srlzr.obj.acl.remove(r)

        for itm in value:
            rule = ResourceACLRule(
                identity=itm.identity,
                scope=itm.scope,
                permission=itm.permission,
                propagate=itm.propagate,
                action=itm.action,
            )

            rule.principal = Principal.filter_by(id=itm.principal.id).one()

            srlzr.obj.acl.append(rule)

        for user in User.filter(
            User.disabled.is_(False), User.member_of.any(keyname="administrators")
        ):
            perms = srlzr.obj.permissions(user)
            if not perms.issuperset(REQUIRED_PERMISSIONS_FOR_ADMINISTATORS):
                for p in REQUIRED_PERMISSIONS_FOR_ADMINISTATORS:
                    if p in perms:
                        continue
                    raise ValidationError(
                        message=gettextf(
                            "Unable to revoke '{permission}' permission for "
                            "'{user}' as the user belongs to the administrators "
                            "group. Administrators must always have ability to "
                            "configure permissions of resources."
                        )(permission=p.label, user=user.display_name)
                    )
                else:
                    assert False


class DescriptionAttr(SColumn["ResourceSerializer"]):
    ctypes = CRUTypes(str | None, str | None, str | None)

    def set(self, srlzr: "ResourceSerializer", value: str | None, *, create: bool) -> None:
        if value is not None:
            value = sanitize(value)
        super().set(srlzr, value, create=create)


class ChildrenAttr(SAttribute["ResourceSerializer"]):
    def get(self, srlzr: "ResourceSerializer") -> bool:
        return len(srlzr.obj.children) > 0


class InterfacesAttr(SAttribute["ResourceSerializer"]):
    def get(self, srlzr: "ResourceSerializer") -> list[ResourceInterfaceIdentity]:
        return [i.getName() for i in srlzr.obj.provided_interfaces()]


class ScopesAttr(SAttribute["ResourceSerializer"]):
    def get(self, srlzr: "ResourceSerializer") -> list[ResourceScopeIdentity]:
        return list(srlzr.obj.scope.keys())


class ResourceSerializer(Serializer[Resource], resource=Resource):
    id = SColumn(read=ResourceScope.read, write=None)
    cls = ClsAttr(read=ResourceScope.read, write=ResourceScope.update, required=True)
    creation_date = SColumn(read=ResourceScope.read, write=None)

    parent = ParentAttr(read=ResourceScope.read, write=ResourceScope.update, required=True)
    owner_user = OwnerUserAttr(read=ResourceScope.read, write=ResourceScope.update, required=False)

    permissions = ACLAttr(read=ResourceScope.read, write=ResourceScope.change_permissions)

    keyname = SColumn(read=ResourceScope.read, write=ResourceScope.update)
    display_name = SColumn(read=ResourceScope.read, write=ResourceScope.update, required=True)
    icon = IconAttr(read=ResourceScope.read, write=None)

    description = DescriptionAttr(read=ResourceScope.read, write=ResourceScope.update)

    children = ChildrenAttr(read=ResourceScope.read, write=None)
    interfaces = InterfacesAttr(read=ResourceScope.read, write=None)
    scopes = ScopesAttr(read=ResourceScope.read, write=None)

    def deserialize(self, *args: Any, **kwargs) -> None:
        from .component import ResourceComponent
        # As the test for uniqueness within group is dependent on two attributes
        # (parent, display_name), it is possible to correctly check its
        # completion after serialization of both attributes.

        # Save old values to track changes
        parent, display_name = self.obj.parent, self.obj.display_name

        super().deserialize(*args, **kwargs)

        if parent != self.parent or display_name != self.display_name:
            with DBSession.no_autoflush:
                conflict = Resource.filter(
                    Resource.parent_id == self.obj.parent.id
                    if self.obj.parent is not None
                    else None,
                    Resource.display_name == self.obj.display_name,
                    Resource.id != self.obj.id,
                ).first()

            if conflict is not None:
                raise DisplayNameNotUnique(conflict.id)

        if self.obj.id is None:
            ResourceComponent.current().quota_check({self.obj.cls: 1})


@Principal.on_find_references.handler
def _on_find_references(event: Principal.on_find_references) -> None:
    principal = event.principal
    data = event.data

    if isinstance(principal, User):
        for resource in Resource.filter_by(owner_user_id=principal.id).all():
            data.append(
                OnFindReferencesData(
                    cls=resource.cls,
                    id=resource.id,
                    autoremove=False,
                )
            )


class ResourceGroup(Resource):
    identity = "resource_group"
    cls_display_name = gettext("Resource group")
    cls_order = 0

    @classmethod
    def check_parent(cls, parent: Resource | None) -> bool:
        # Group can be either root or subgroup in other group
        return (parent is None) or isinstance(parent, ResourceGroup)
