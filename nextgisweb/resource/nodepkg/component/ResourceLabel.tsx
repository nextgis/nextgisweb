import type { ReactNode } from "react";

import type { ResourceCls } from "@nextgisweb/resource/type/api";

import { ResourceIcon } from "../icon";

import { ResourceLink } from "./ResourceLink";

import "./ResourceLabel.less";

export interface ResourceLabelProps {
  cls?: ResourceCls;
  icon?: string;
  resourceId?: number;
  label: ReactNode;
}

export function ResourceLabel({
  cls,
  icon,
  label,
  resourceId,
}: ResourceLabelProps) {
  return (
    <div className="ngw-resource-resource-label">
      {(cls || icon) && (
        <span className="icon">
          <ResourceIcon identity={cls} icon={icon} />
        </span>
      )}
      <span className="label">{label}</span>
      {typeof resourceId === "number" && (
        <ResourceLink
          className="link"
          target="_blank"
          resourceId={resourceId}
        />
      )}
    </div>
  );
}
