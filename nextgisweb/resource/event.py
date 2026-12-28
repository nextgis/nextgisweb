from collections.abc import Callable

from msgspec import Struct
from zope.event import notify
from zope.event.classhandler import handler

from nextgisweb.pyramid.tomb import Request

from .model import Resource


class AfterResourcePut:
    def __init__(self, resource: Resource, request: Request) -> None:
        self.resource = resource
        self.request = request

    def __repr__(self) -> str:
        return self.__class__.__name__


class AfterResourceCollectionPost:
    def __init__(self, resource: Resource, request: Request) -> None:
        self.resource = resource
        self.request = request

    def __repr__(self) -> str:
        return self.__class__.__name__


class OnChildClasses(Struct, kw_only=True):
    parent: Resource
    classes: set[type[Resource]]

    @classmethod
    def handler(cls, fn: Callable) -> None:
        handler(cls, fn)

    @classmethod
    def apply(cls, parent: Resource, classes: set[type[Resource]]) -> set[type[Resource]]:
        obj = cls(parent=parent, classes=classes)
        notify(obj)
        return obj.classes


class OnDeletePrompt(Struct, kw_only=True):
    resource: Resource
    result: bool = True

    @classmethod
    def handler(cls, fn: Callable) -> None:
        handler(cls, fn)

    @classmethod
    def apply(cls, resource: Resource) -> bool:
        obj = cls(resource=resource)
        notify(obj)
        return obj.result

    def veto(self) -> None:
        self.result = False
