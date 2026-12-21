import type { SVGProps } from "react";

import { SvgIcon } from "@nextgisweb/gui/svg-icon";
import { resourceIconId } from "@nextgisweb/resource/blueprint";
import type { ResourceCls, ResourceRead } from "@nextgisweb/resource/type/api";

import MAllowIcon from "@nextgisweb/icon/material/check_circle/fill";
import MDenyIcon from "@nextgisweb/icon/material/do_not_disturb_on/fill";

export function ResourceIcon({
  identity,
  resource,
  icon: iconProp,
  ...props
}: SVGProps<SVGSVGElement> & {
  icon?: string;
  identity?: ResourceCls;
  resource?: ResourceRead;
}) {
  const icon = iconProp
    ? iconProp
    : resource?.icon
      ? resource.icon
      : resourceIconId(identity || "resource");
  console.log(icon);
  return <SvgIcon icon={icon} {...props} />;
}

export function AllowIcon(props: SVGProps<SVGSVGElement>) {
  return <MAllowIcon style={{ color: "var(--success)" }} {...props} />;
}

export function DenyIcon(props: SVGProps<SVGSVGElement>) {
  return <MDenyIcon style={{ color: "var(--danger)" }} {...props} />;
}
