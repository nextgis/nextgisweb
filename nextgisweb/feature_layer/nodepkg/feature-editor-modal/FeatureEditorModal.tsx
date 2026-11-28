import { useCallback, useEffect, useState } from "react";

import { Button, Modal } from "@nextgisweb/gui/antd";
import type { ModalProps } from "@nextgisweb/gui/antd";
import { EditorModal } from "@nextgisweb/gui/editor-modal/EditorModal";
import { assert } from "@nextgisweb/jsrealm/error";
import { gettext } from "@nextgisweb/pyramid/i18n";

import { FeatureEditorStore } from "../feature-editor/FeatureEditorStore";
import { FeatureEditorWidget } from "../feature-editor/FeatureEditorWidget";
import type { FeatureEditorWidgetProps } from "../feature-editor/type";

export interface FeatureEditorModalProps extends ModalProps {
  editorOptions?: FeatureEditorWidgetProps;
}

const msgCancel = gettext("Cancel");
const [msgConfirmTitle, msgConfirmContent] = [
  gettext("Are you sure?"),
  gettext("Unsaved changes will be lost if you close the window."),
];

export function FeatureEditorModal({
  open: openProp,
  editorOptions,
  onCancel,
  ...modalProps
}: FeatureEditorModalProps) {
  const [open, setOpen] = useState(openProp);
  const { resourceId, featureId, featureItem, geometry, onSave, mode, onOk } =
    editorOptions || {};
  const [modal, contextHolder] = Modal.useModal();

  assert(typeof resourceId === "number");
  const [store] = useState(
    () =>
      new FeatureEditorStore({
        featureId: typeof featureId === "number" ? featureId : null,
        resourceId,
        featureItem,
        geometry,
      })
  );

  const close = () => {
    setOpen(false);
  };

  type HandleCloseType = NonNullable<ModalProps["onCancel"]>;
  const handleClose: HandleCloseType = useCallback(
    (e) => {
      const close_ = () => {
        onCancel?.(e);
        close();
      };

      if (store.dirty) {
        modal.confirm({
          title: msgConfirmTitle,
          content: msgConfirmContent,
          onOk: close_,
        });
      } else {
        close_();
      }
    },
    [modal, onCancel, store.dirty]
  );

  useEffect(() => {
    setOpen(openProp);
  }, [openProp]);

  return (
    <>
      <EditorModal
        open={open}
        onCancel={handleClose}
        closable={false}
        className="ngw-feature-layer-feature-editor-modal"
        {...modalProps}
      >
        <FeatureEditorWidget
          {...editorOptions}
          resourceId={resourceId}
          featureId={featureId}
          store={store}
          mode={mode}
          onSave={(e) => {
            close();
            onSave?.(e);
          }}
          onOk={(dirtyValue, item) => {
            close();
            onOk?.(dirtyValue, item);
          }}
          toolbar={{
            rightActions: [
              {
                type: "component",
                key: "cancel",
                content: (
                  <Button
                    onClick={(e) =>
                      handleClose(e as Parameters<HandleCloseType>[0])
                    }
                  >
                    {msgCancel}
                  </Button>
                ),
              },
            ],
          }}
        />
      </EditorModal>
      {contextHolder}
    </>
  );
}
