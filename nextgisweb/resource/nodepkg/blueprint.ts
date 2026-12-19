import { route } from "@nextgisweb/pyramid/api";
import type { ResourceCls } from "@nextgisweb/resource/type/api";

const data = await route("resource.blueprint").get({ cache: true });

export const { resources, scopes, categories } = data;

const resourceIconIdMapping = Object.fromEntries(
  Object.values(resources).map((r) => [r.identity, r.icon])
);

export function resourceIconId(cls: ResourceCls): string {
  return resourceIconIdMapping[cls];
}
