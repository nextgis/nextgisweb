import { observer } from "mobx-react-lite";
import { useCallback, useMemo, useRef, useState } from "react";

import type { EditorWidgetProps } from "@nextgisweb/feature-layer/feature-editor/type";
import { useFileUploader } from "@nextgisweb/file-upload";
import { FileUploaderButton } from "@nextgisweb/file-upload/file-uploader";
import type { UploaderMeta } from "@nextgisweb/file-upload/file-uploader/type";
import { ActionToolbar } from "@nextgisweb/gui/action-toolbar";
import type { ActionToolbarAction } from "@nextgisweb/gui/action-toolbar";
import { Button, Input, Table, Upload, message } from "@nextgisweb/gui/antd";
import { RemoveIcon } from "@nextgisweb/gui/icon";
import { formatSize } from "@nextgisweb/gui/util";
import { gettext } from "@nextgisweb/pyramid/i18n";

import ImageThumbnail from "../image-thumbnail";
import { AttachmentPreviewGroup } from "../image-thumbnail/component/AttachmentPreviewGroup";

import AttachmentEditorStore from "./AttachmentEditorStore";
import type { DataSource } from "./type";
import { isImageItem } from "./util/isImageItem";
import "./AttachmentEditor.less";

const AttachmentEditor = observer(
  ({ store }: EditorWidgetProps<AttachmentEditorStore>) => {
    const multiple = true;
    const [messageApi, contextHolder] = message.useMessage();
    const [width] = useState(80);
    const previewRef = useRef<HTMLDivElement>(null);

    const [store_] = useState<AttachmentEditorStore>(() => {
      if (store) {
        return store;
      }
      return new AttachmentEditorStore({});
    });

    const dataSource = useMemo<DataSource[]>(() => {
      if (Array.isArray(store_.value)) {
        return store_.value;
      }
      return [];
    }, [store_.value]);

    const imageAttachments = useMemo(
      () => dataSource.filter(isImageItem),
      [dataSource]
    );

    const onChange = useCallback(
      (meta_?: UploaderMeta) => {
        if (!meta_) {
          return;
        }
        const metaList = Array.isArray(meta_) ? meta_ : [meta_];
        store_.append(metaList);
      },
      [store_]
    );

    const { props } = useFileUploader({
      openFileDialogOnClick: false,
      onChange,
      onError: messageApi.error,
      multiple,
    });

    const updateField = useCallback(
      (field: string, row: DataSource, value: string) => {
        store_.updateItem(row, field, value);
      },
      [store_]
    );

    const handleDelete = useCallback(
      (row: object) => {
        store_.deleteItem(row as DataSource);
      },
      [store_]
    );

    const editableField = useCallback(
      (field: string) =>
        function EditableField(text: string, row: object) {
          const r = row as DataSource;
          return (
            <Input
              value={text}
              onChange={(e) => {
                updateField(field, r, e.target.value);
              }}
            />
          );
        },
      [updateField]
    );

    const actions = useMemo<ActionToolbarAction[]>(
      () => [
        {
          type: "component",
          key: "file-uploader-button",
          content: (
            <FileUploaderButton multiple={multiple} onChange={onChange} />
          ),
        },
      ],
      [multiple, onChange]
    );

    return (
      <div className="ngw-feature-attachment-editor">
        {contextHolder}
        <ActionToolbar pad borderBlockEnd actions={actions} />
        <AttachmentPreviewGroup
          attachments={imageAttachments}
          resourceId={store_.resourceId}
          featureId={store_.featureId}
        >
          <Upload {...props}>
            <Table
              rowKey={(record) => {
                const r = record as DataSource;
                return "file_upload" in r ? r.file_upload.id : r.id;
              }}
              dataSource={dataSource}
              columns={[
                {
                  key: "preview",
                  className: "preview",
                  render: (_, row) => {
                    const r = row as DataSource;
                    if (!isImageItem(r)) return "";
                    return (
                      <ImageThumbnail
                        attachment={r}
                        resourceId={store_.resourceId}
                        featureId={store_.featureId}
                        width={width}
                        height={width}
                      />
                    );
                  },
                },
                {
                  dataIndex: "name",
                  className: "name",
                  title: gettext("File name"),
                  render: editableField("name"),
                },
                {
                  dataIndex: "size",
                  className: "size",
                  title: gettext("Size"),
                  render: (text: number) => formatSize(text),
                },
                {
                  dataIndex: "description",
                  className: "description",
                  title: gettext("Description"),
                  render: editableField("description"),
                },
                {
                  key: "actions",
                  title: "",
                  render: (_, record) => (
                    <Button
                      onClick={() => handleDelete(record)}
                      type="text"
                      shape="circle"
                      icon={<RemoveIcon />}
                    />
                  ),
                },
              ]}
              parentHeight
              size="small"
            />
          </Upload>
        </AttachmentPreviewGroup>
        <div ref={previewRef}></div>
      </div>
    );
  }
);

AttachmentEditor.displayName = "AttachmentEditor";
export default AttachmentEditor;
