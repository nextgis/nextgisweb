import { action, computed, observableRef } from "mobx";

import { mapper, validate } from "@nextgisweb/gui/arm";
import type { PostgisConnectionRead } from "@nextgisweb/postgis/type/api";
import type { EditorStore } from "@nextgisweb/resource/type";

const {
  hostname,
  port,
  sslmode,
  username,
  password,
  database,
  user_context,
  where_allowlist: whereAllowlist,
  $load: mapperLoad,
  $error: mapperError,
  $dirty: mapperDirty,
} = mapper<ConnectionStore, PostgisConnectionRead>({
  validateIf: (o) => o.validate,
});

hostname.validate(validate.string({ minLength: 1 }));
username.validate(validate.string({ minLength: 1 }));
password.validate(validate.string({ minLength: 1 }));
database.validate(validate.string({ minLength: 1 }));

export class ConnectionStore implements EditorStore<PostgisConnectionRead> {
  readonly identity = "postgis_connection";

  readonly hostname = hostname.init("", this);
  readonly port = port.init(null, this);
  readonly sslmode = sslmode.init(null, this);
  readonly username = username.init("", this);
  readonly password = password.init("", this);
  readonly database = database.init("", this);
  readonly user_context = user_context.init(false, this);
  readonly whereAllowlist = whereAllowlist.init(
    { functions: [], operators: [] },
    this
  );

  @observableRef accessor validate = false;

  @action
  load(value: PostgisConnectionRead) {
    mapperLoad(this, value);
  }

  dump(): PostgisConnectionRead | undefined {
    if (!this.dirty) return undefined;
    return {
      ...this.hostname.jsonPart(),
      ...this.port.jsonPart(),
      ...this.sslmode.jsonPart(),
      ...this.username.jsonPart(),
      ...this.password.jsonPart(),
      ...this.database.jsonPart(),
      ...this.whereAllowlist.jsonPart(),
      ...this.user_context.jsonPart(),
    };
  }

  @computed
  get dirty(): boolean {
    return mapperDirty(this);
  }

  @computed
  get isValid(): boolean {
    return mapperError(this) === false;
  }
}
