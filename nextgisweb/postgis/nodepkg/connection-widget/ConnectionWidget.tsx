import { observer } from "mobx-react-lite";

import {
  CheckboxValue,
  InputNumber,
  InputValue,
  PasswordValue,
  Select,
} from "@nextgisweb/gui/antd";
import { LotMV } from "@nextgisweb/gui/arm";
import { Area, Lot } from "@nextgisweb/gui/mayout";
import type { PostgisConnectionRead } from "@nextgisweb/postgis/type/api";
import { gettext } from "@nextgisweb/pyramid/i18n";
import type { EditorWidget } from "@nextgisweb/resource/type";

import type { ConnectionStore } from "./ConnectionStore";

/* prettier-ignore */ const
msgWhereFnLabel = gettext("WHERE functions"),
msgWhereFnPlaceholder = gettext("Add function"),
msgWhereOpLabel = gettext("WHERE operators"),
msgWhereOpPlaceholder = gettext("Add operator"),
msgWhereFnOpHelp = gettext("For security reasons, only a limited set of safe functions and operators is allowed in layer WHERE clauses by default. You can specify additional functions here. Only include those you trust.");

const sslmodes: { value: PostgisConnectionRead["sslmode"] }[] = [
  { value: "disable" },
  { value: "allow" },
  { value: "prefer" },
  { value: "require" },
  { value: "verify-ca" },
  { value: "verify-full" },
];

export const ConnectionWidget: EditorWidget<ConnectionStore> = observer(
  ({ store }) => {
    return (
      <Area
        pad
        cols={["auto", "auto", "auto", "auto", "min-content", "min-content"]}
      >
        <LotMV
          span={4}
          label={gettext("Host")}
          value={store.hostname}
          component={InputValue}
        />
        <LotMV
          label={gettext("Port")}
          value={store.port}
          component={InputNumber}
          props={{
            min: 1,
            max: 65535,
            placeholder: "5432",
            controls: false,
          }}
        />
        <LotMV
          label={gettext("SSL mode")}
          value={store.sslmode}
          component={Select}
          props={{
            options: sslmodes,
            allowClear: true,
            placeholder: "prefer",
            popupMatchSelectWidth: false,
          }}
        />
        <LotMV
          span={3}
          label={gettext("User")}
          value={store.username}
          component={InputValue}
        />
        <LotMV
          span={3}
          label={gettext("Password")}
          value={store.password}
          component={PasswordValue}
          props={{
            visibilityToggle: false,
            autoComplete: "new-password",
          }}
        />
        <LotMV
          row
          label={gettext("Database")}
          value={store.database}
          component={InputValue}
        />
        <Lot row label={msgWhereFnLabel} help={msgWhereFnOpHelp}>
          <Select
            style={{ width: "100%" }}
            mode="tags"
            tokenSeparators={[",", " "]}
            placeholder={msgWhereFnPlaceholder}
            value={store.whereAllowlist.value?.functions ?? []}
            onChange={(value) => {
              store.whereAllowlist.setter({
                operators: store.whereAllowlist.value?.operators ?? [],
                functions: value,
              });
            }}
          />
        </Lot>
        <Lot row label={msgWhereOpLabel} help={msgWhereFnOpHelp}>
          <Select
            style={{ width: "100%" }}
            mode="tags"
            tokenSeparators={[",", " "]}
            placeholder={msgWhereOpPlaceholder}
            value={store.whereAllowlist.value?.operators ?? []}
            onChange={(value) => {
              store.whereAllowlist.setter({
                operators: value,
                functions: store.whereAllowlist.value?.functions ?? [],
              });
            }}
          />
        </Lot>
        <LotMV
          row
          label={false}
          value={store.user_context}
          props={{
            children: gettext("Pass user context"),
          }}
          component={CheckboxValue}
        />
      </Area>
    );
  }
);

ConnectionWidget.displayName = "ConnectionWidget";
ConnectionWidget.title = gettext("PostGIS connection");
ConnectionWidget.activateOn = { create: true, update: true };
ConnectionWidget.order = -50;
