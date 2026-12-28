import re

from sqlalchemy import BigInteger, func, select

from nextgisweb.env import DBSession, gettext

from nextgisweb.auth import OnUserLogin, User
from nextgisweb.core import CoreComponent

from .component import ResourceComponent
from .model import ResourceACLRule, ResourceGroup


def parent_group(create: bool = False) -> ResourceGroup | None:
    comp = ResourceComponent.current()
    res = ResourceGroup.filter_by(keyname=comp.options["home.keyname"]).first()

    if res is None and create:
        translate = CoreComponent.current().localizer().translate
        res = ResourceGroup(
            parent_id=0,
            keyname=comp.options["home.keyname"],
            owner_user=ResourceGroup.filter_by(id=0).one().owner_user,
            display_name=translate(gettext("User resources")),
        )
        res.acl.append(
            ResourceACLRule(
                action="allow",
                propagate=False,
                principal=User.filter_by(keyname="authenticated").one(),
                scope="resource",
                permission="read",
            )
        )
        res.persist()
        DBSession.flush()

    return res


def user_group(user: User, create: bool = False) -> ResourceGroup | None:
    if (parent := parent_group()) is None:
        return None

    if groups := ResourceComponent.current().options["home.groups"]:
        for g in user.member_of:
            if g.keyname in groups:
                break
        else:
            return None

    res = ResourceGroup.filter_by(
        owner_user_id=user.id,
        parent_id=parent.id,
    ).first()

    if res is None and create:
        pattern = r"^" + re.escape(user.display_name) + r"( \d+)?$"
        qseq = select(
            func.max(
                func.coalesce(
                    func.substring(ResourceGroup.display_name, r"\d+$").cast(BigInteger), 1
                )
            )
        )
        qseq = qseq.filter(ResourceGroup.parent_id == parent.id)
        qseq = qseq.filter(ResourceGroup.display_name.regexp_match(pattern))
        seq_num = DBSession.execute(qseq).scalar()

        display_name = user.display_name
        if seq_num is not None:
            display_name += " " + str(seq_num + 1)

        res = ResourceGroup(
            parent_id=parent.id,
            owner_user_id=user.id,
            display_name=display_name,
        )

        res.acl.append(
            ResourceACLRule(
                action="allow",
                propagate=True,
                principal=user,
            )
        )

        res.persist()
        DBSession.flush()

    return res


def on_user_login(event: OnUserLogin) -> None:
    if not ResourceComponent.current().options["home.enabled"]:
        return

    if (res := user_group(event.user, create=True)) is None:
        return

    if not event.next_url:
        event.next_url = event.request.route_url("resource.show", id=res.id)
