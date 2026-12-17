from nextgisweb.feature_layer import FeatureLayerMixin
from nextgisweb.resource import DataScope, Resource
from nextgisweb.resource.attr import ResourceAttr, ResourceAttrContext

from .model import FeatureAttachment


class FeatureAttachmentAttrHasImages(ResourceAttr, tag="feature_attachment.has_images"):
    def __call__(self, obj: Resource, ctx: ResourceAttrContext) -> bool:
        return (
            isinstance(obj, FeatureLayerMixin)
            and obj.has_permission(DataScope.read, ctx.user)
            and FeatureAttachment.has_images(obj.id)
        )
