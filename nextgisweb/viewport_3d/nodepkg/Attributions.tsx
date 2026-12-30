import { Fragment } from "react";

import pyramidSettings from "@nextgisweb/pyramid/client-settings";

const SAFE_URL_RE = new RegExp(pyramidSettings.urlSafePattern);

export interface Attribution {
  text: string;
  url?: string | null;
}

/** Data source attributions in the map corner, as OSM requires */
export function Attributions({ items }: { items: Attribution[] }) {
  if (!items.length) return null;
  return (
    <div className="attribution">
      {items.map(({ text, url }, idx) => (
        <Fragment key={idx}>
          {idx > 0 && " | "}
          {url && SAFE_URL_RE.test(url) ? (
            <a href={url} target="_blank" rel="noopener noreferrer">
              {text}
            </a>
          ) : (
            text
          )}
        </Fragment>
      ))}
    </div>
  );
}
