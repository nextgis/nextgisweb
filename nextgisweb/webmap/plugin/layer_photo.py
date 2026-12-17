from nextgisweb.feature_attachment.model import FeatureAttachment
from nextgisweb.feature_layer import FeatureLayerMixin
from nextgisweb.jsrealm import jsentry
from nextgisweb.resource import DataScope

from .base import WebmapLayerPlugin


class LayerPhotoPlugin(WebmapLayerPlugin):
    entry = jsentry("@nextgisweb/webmap/plugin/layer-photo")

    @classmethod
    def get_payload(cls, *, layer, user, **kwargs):
        if not isinstance(layer, FeatureLayerMixin):
            return None
        if not layer.has_permission(DataScope.read, user):
            return None

        return dict(has_photos=FeatureAttachment.has_images(layer.id))
