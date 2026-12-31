import { globSync } from "glob";
import * as fs from "node:fs";
import { createRequire } from "node:module";
import * as path from "node:path";
import { performance } from "node:perf_hooks";
import { fileURLToPath } from "node:url";

import { logger } from "@rsbuild/core";
import type { Rspack } from "@rsbuild/core";
import { sortBy } from "lodash-es";
import { TsCheckerRspackPlugin } from "ts-checker-rspack-plugin";

import config from "./config";
import { COLLECTIONS } from "./icon/util.cjs";
import tagParser from "./tag-parser";
import { formatDuration, stripIndex } from "./util";

const require = createRequire(import.meta.url);
const __dirname = path.dirname(fileURLToPath(import.meta.url));

type EntryType = "entrypoint" | "plugin" | "registry" | "testentry";

type ParsedEntry = {
  type: EntryType | string;
  entrypoint?: string;
  plugin?: string;
  registry?: string;
  testentry?: string;
};

type Entry = ParsedEntry & {
  entry: string;
  fullname: string;
};

type Registry = {
  component: string | null;
  entry: string;
  fullname: string;
  loaderFile: string;
  loaderModule: string;
  pluginFiles: string[];
  pluginModules: string[];
};

type RegistryState = {
  entries: Entry[];
  registries: Record<string, Registry>;
  fileToRegistry: Record<string, Registry>;
  loaderContents: Record<string, string>;
  files: string[];
};

type LocaleInfo = {
  key: string;
  original: string;
  filename: string;
};

function scanForEntries(): { entries: Entry[]; files: string[] } {
  const result: Entry[] = [];
  const files: string[] = [];
  for (const pkg of config.packages) {
    for (const candidate of globSync("**/*.{js,ts,tsx}", {
      cwd: pkg.path,
      ignore: ["node_modules/**", "contrib/**", "**/*.inc.*"],
    })) {
      const fn = pkg.path + "/" + candidate;
      files.push(path.resolve(fn));
      const tag = tagParser(fn);
      if (tag) {
        result.push({
          ...tag,
          entry: pkg.name + "/" + stripIndex(candidate),
          fullname: path.resolve(fn),
        });
      }
    }
  }
  return { entries: result, files };
}

const registryExtensions = [
  "",
  ".js",
  ".ts",
  ".tsx",
  "/index.js",
  "/index.ts",
  "/index.tsx",
];

function normalizePath(value: string): string {
  return path.resolve(value).replaceAll("\\", "/");
}

// Watchpack accepts regexes alongside existing glob patterns, but not functions
// in that array. The set must remain dynamic for newly discovered registries.
class RegistryIgnorePattern extends RegExp {
  constructor(private readonly isRegistryFile: (value: string) => boolean) {
    super("(?!)");
  }

  override test(value: string): boolean {
    return this.isRegistryFile(value);
  }
}

function resolveRegistryRequest(
  state: RegistryState,
  context: string | undefined,
  request: string | undefined
): Registry | undefined {
  if (!request) return;

  if (request.startsWith(".") && context) {
    const base = path.resolve(context, request);
    for (const ext of registryExtensions) {
      const candidate = normalizePath(base + ext);
      const registry = state.fileToRegistry[candidate];
      if (registry) return registry;
    }
  } else if (path.isAbsolute(request)) {
    return state.fileToRegistry[normalizePath(request)];
  } else {
    return state.registries[request];
  }
}

function shouldRedirectToRegistryLoader(
  issuer: string | undefined,
  registry: Registry
): boolean {
  if (!issuer) return true;

  issuer = normalizePath(issuer);
  if (issuer === normalizePath(registry.loaderFile)) return false;
  if (registry.pluginFiles.map(normalizePath).includes(issuer)) return false;
  return true;
}

function registryRedirect(
  state: RegistryState,
  context: string | undefined,
  request: string | undefined,
  issuer: string | undefined
): string | undefined {
  const registry = resolveRegistryRequest(state, context, request);
  if (registry && shouldRedirectToRegistryLoader(issuer, registry)) {
    return registry.loaderFile;
  }
}

function pyramidI18nRedirect(
  context: string | undefined,
  request: string | undefined,
  issuer: string | undefined
): string | undefined {
  if (!context || !request || !issuer) return;

  let match = false;
  if (request === "@nextgisweb/pyramid/i18n") {
    match = true;
  } else if (request.startsWith(".") && request.endsWith("/i18n")) {
    const joined = normalizePath(path.resolve(context, request));
    match = joined.endsWith("/nextgisweb/pyramid/nodepkg/i18n");
  }

  if (match) {
    const comp =
      config.pathToComponent(issuer) || config.pathToComponent(context);
    if (comp) return `@nextgisweb/jsrealm/i18n/comp/${comp}.inc`;
  }
}

const plRegExp = /\s+from\s+["](@nextgisweb\/[^"]*)["];/g;
function prepareRegistries(
  previousState: RegistryState | undefined,
  ignoredRegistryFiles: Set<string>
): {
  state: RegistryState;
  changedFiles: string[];
} {
  const started = performance.now();
  const { entries: entrypoints, files } = scanForEntries();
  const registries: Record<string, Registry> = {};
  const fileToRegistry: Record<string, Registry> = {};
  const loaderContents: Record<string, string> = {};
  const changedFiles: string[] = [];

  entrypoints
    .filter(({ type }) => type === "registry")
    .forEach(({ entry, fullname }) => {
      const loaderFile = fullname.replace(/\.[tj]?sx?$/, ".inc.ts");
      const loaderModule = fullname.replace(/(\.[tj]?sx?)?$/, ".inc");
      fileToRegistry[normalizePath(fullname)] = registries[entry] = {
        component: config.pathToComponent(fullname),
        entry,
        fullname,
        loaderFile,
        loaderModule,
        pluginFiles: [],
        pluginModules: [],
      };
    });

  ignoredRegistryFiles.clear();
  for (const { loaderFile } of Object.values(registries)) {
    ignoredRegistryFiles.add(normalizePath(loaderFile));
  }

  entrypoints
    .filter(({ type }) => type === "plugin")
    .forEach(({ entry, plugin, fullname }) => {
      let registry = plugin;
      if (!registry) {
        const body = fs.readFileSync(fullname, "utf8");
        for (const [_, n] of body.matchAll(plRegExp)) {
          if (registries[n] !== undefined) {
            registry = n;
            break;
          }
        }
      }

      const registryObject = registry ? registries[registry] : undefined;
      if (registryObject) {
        registryObject.pluginFiles.push(fullname);
        registryObject.pluginModules.push(entry);
      } else {
        console.log(`Registry missing for ${entry}`);
      }
    });

  const elapsed = performance.now() - started;
  const count = (type: EntryType) =>
    entrypoints.filter((entry) => entry.type === type).length;
  const quantity = (value: number, singular: string, plural = `${singular}s`) =>
    `${value} ${value === 1 ? singular : plural}`;
  logger.info(
    `jsrealm: scanned ${quantity(files.length, "file")} across ${quantity(config.packages.length, "package")} ` +
      `in ${formatDuration(elapsed)}`
  );
  logger.info(
    `jsrealm: found ${quantity(count("entrypoint"), "entrypoint")}, ` +
      `${quantity(count("registry"), "registry", "registries")}, ` +
      `${quantity(count("plugin"), "plugin")}, and ${quantity(count("testentry"), "testentry", "testentries")}`
  );

  entrypoints
    .filter(({ type }) => type === "registry")
    .forEach(({ entry, fullname, registry }) => {
      const registryName = registry || config.pathToModule(fullname, true);
      if (!registryName) {
        throw new Error(`Registry module missing for ${fullname}`);
      }

      const registryObject = registries[registryName];
      if (!registryObject) {
        throw new Error(`Unknown registry "${registryName}" in ${fullname}`);
      }
      const plugins = registryObject.pluginModules;

      const code = [
        `/// <reference types="@rspack/core/module" />`,
        `/* eslint-disable prettier/prettier */`,
        `/* eslint-disable import-x/order */`,
        `/* eslint-disable import-x/namespace */`,
        `/* eslint-disable @typescript-eslint/no-unused-expressions */`,
        ``,
        `import { registry } from "${entry}";`,
        ...plugins.map((f, i) => `import * as p${i + 1} from "${f}";`),
        ``,
        `export * from "${entry}";`,
      ];

      if (registryName === "@nextgisweb/jsrealm/entrypoint/registry") {
        code.push(``, `// JSRealm entries`);
        config.jsrealm.entries.forEach(([component, module]) => {
          code.push(
            ``,
            `registry.register("${component}", {`,
            `  identity: "${module}",`,
            `  value: () => import("${module}"),`,
            `});`
          );
        });

        // Register entrypoint marked with "@entrypoint" in the entrypoint
        // registry. Eventually, we'll eliminate "@entrypoint" marker at
        // all, and this block will be deleted.

        code.push(``, `// Legacy @entrypoints`);
        entrypoints
          .filter(({ type }) => type === "entrypoint")
          .forEach(({ entry, fullname }) => {
            const component = config.pathToComponent(fullname);
            code.push(
              ``,
              `registry.register("${component}", {`,
              `  identity: "${entry}",`,
              `  value: () => import("${entry}"),`,
              `});`
            );
          });

        code.push(``, `// Other`, ``);
      } else if (registryName === "@nextgisweb/jsrealm/plugin/meta") {
        for (const [entry, itm] of Object.entries(registries)) {
          // Do not include meta registry itself
          if (entry === registryName) continue;
          code.push(
            ``,
            `registry.registerLoader(`,
            `  "${itm.component}",`,
            `  () => import("${entry}").then(({ registry }) => registry as any),`,
            `  { identity: "${entry}" }`,
            `);`
          );
        }
      } else if (registryName === "@nextgisweb/jsrealm/testentry/registry") {
        const testentries = sortBy(
          entrypoints
            .filter(({ type }) => type === "testentry")
            .map(({ entry, testentry, fullname }) => ({
              component: config.pathToComponent(fullname),
              driver: testentry,
              entry,
            })),
          ["entry"]
        );

        for (const { component, driver, entry } of testentries) {
          code.push(
            ``,
            `registry.register("${component}", {`,
            `  identity: "${entry}",`,
            `  driver: "${driver}",`,
            `  value: () => import("${entry}")`,
            `});`
          );
        }
      }

      code.push("", "registry.seal();");

      if (plugins.length > 0) {
        // Side-effect to prevent tree shaking
        const px = plugins.map((_, i) => `p${i + 1}`);
        code.push("", `[${px.join(", ")}];`);
      }

      code.push(
        "",
        `// Registry instances cannot be safely updated in place.`,
        `if (import.meta.webpackHot) import.meta.webpackHot.decline();`
      );

      const codeString = code.join("\n") + "\n";
      const changedOnDisk =
        !fs.existsSync(registryObject.loaderFile) ||
        fs.readFileSync(registryObject.loaderFile, "utf8") !== codeString;
      if (changedOnDisk) {
        fs.writeFileSync(registryObject.loaderFile, codeString);
      }
      // Another compiler may already have written these contents.
      if (
        changedOnDisk ||
        (previousState &&
          previousState.loaderContents[registryObject.loaderFile] !==
            codeString)
      ) {
        changedFiles.push(registryObject.loaderFile);
      }
      loaderContents[registryObject.loaderFile] = codeString;
    });

  return {
    state: {
      entries: entrypoints,
      registries,
      fileToRegistry,
      loaderContents,
      files,
    },
    changedFiles,
  };
}

const REGISTRY_REPLACEMENT_PLUGIN = "RegistryReplacementPlugin";

function createRegistryReplacementPlugin(): Rspack.RspackPluginInstance {
  const watchingRegistryFiles = new Set<Set<string>>();
  const isRegistryFile = (file: string) => {
    const normalized = normalizePath(file);
    for (const files of watchingRegistryFiles) {
      if (files.has(normalized)) return true;
    }
    return false;
  };

  function apply(compiler: Rspack.Compiler) {
    let state: RegistryState | undefined;
    let initialScanFailed = false;
    let configuredWatching: typeof compiler.watching;
    let registryChanges: string[] = [];
    const ignoredRegistryFiles = new Set<string>();

    const refresh = () => {
      const watching = compiler.watching;
      if (compiler.watchMode && watching && watching !== configuredWatching) {
        watchingRegistryFiles.add(ignoredRegistryFiles);
        const options = watching.watchOptions;
        const ignored = options.ignored;
        if (typeof ignored === "function") {
          options.ignored = (file) => ignored(file) || isRegistryFile(file);
        } else {
          options.ignored = [
            ...(Array.isArray(ignored) ? ignored : ignored ? [ignored] : []),
            new RegistryIgnorePattern(isRegistryFile),
          ];
        }
        configuredWatching = watching;
      }
      let prepared: ReturnType<typeof prepareRegistries>;
      try {
        prepared = prepareRegistries(state, ignoredRegistryFiles);
      } catch (err) {
        if (!compiler.watchMode) throw err;
        // An exception thrown from watchRun would stop watching for good.
        logger.error(
          `jsrealm: failed to update registries: ${err instanceof Error ? err.message : err}`
        );
        initialScanFailed = !state;
        registryChanges = [];
        return;
      }
      const { state: nextState, changedFiles } = prepared;
      registryChanges = changedFiles;
      if (compiler.watchMode && state) {
        for (const [action, previous, current] of [
          ["new", state.entries, nextState.entries],
          ["removed", nextState.entries, state.entries],
        ] as const) {
          const known = new Set(
            previous.map(({ type, entry }) => `${type}\0${entry}`)
          );
          for (const { type, entry } of current) {
            if (
              type !== "registry" &&
              type !== "plugin" &&
              type !== "testentry"
            ) {
              continue;
            }
            const key = `${type}\0${entry}`;
            if (!known.has(key)) {
              logger.info(`jsrealm: ${action} ${type} ${entry}`);
              known.add(key);
            }
          }
        }
      }
      const registriesChanged = state
        ? Object.keys(state.fileToRegistry).sort().join("\n") !==
          Object.keys(nextState.fileToRegistry).sort().join("\n")
        : initialScanFailed;
      state = nextState;
      initialScanFailed = false;
      const modifiedFiles = new Set(compiler.modifiedFiles);
      for (const filename of changedFiles) {
        // Generated files must be invalidated in this compilation, not the next.
        modifiedFiles.add(filename);
        compiler.inputFileSystem?.purge?.(filename);
      }
      if (registriesChanged) {
        // Existing imports may now resolve to a different registry loader.
        for (const filename of state.files) modifiedFiles.add(filename);
      }
      compiler.modifiedFiles = modifiedFiles;
    };

    compiler.hooks.beforeRun.tap(REGISTRY_REPLACEMENT_PLUGIN, refresh);
    compiler.hooks.watchRun.tap(REGISTRY_REPLACEMENT_PLUGIN, refresh);
    compiler.hooks.watchClose.tap(REGISTRY_REPLACEMENT_PLUGIN, () => {
      watchingRegistryFiles.delete(ignoredRegistryFiles);
    });
    // pluginTypeCheck enables checking unless its enable option is exactly false.
    if (config.debug && config.jsrealm.tscheck !== false) {
      TsCheckerRspackPlugin.getCompilerHooks(compiler).start.tap(
        REGISTRY_REPLACEMENT_PLUGIN,
        (change) =>
          !compiler.watchMode || registryChanges.length === 0
            ? change
            : {
                ...change,
                changedFiles: [
                  ...new Set([
                    ...(change.changedFiles ?? []),
                    ...registryChanges,
                  ]),
                ],
              }
      );
    }

    compiler.hooks.compilation.tap(
      REGISTRY_REPLACEMENT_PLUGIN,
      (compilation, { normalModuleFactory }) => {
        const compilationState = state;
        if (compiler.watchMode) {
          // Watch packages even without a state to recover from a failed scan.
          for (const pkg of config.packages) {
            compilation.contextDependencies.add(pkg.path);
          }
          for (const filename of compilationState?.files ?? []) {
            compilation.fileDependencies.add(filename);
          }
        } else if (!compilationState) {
          throw new Error("Registries were not prepared before compilation");
        }
        normalModuleFactory.hooks.beforeResolve.tap(
          REGISTRY_REPLACEMENT_PLUGIN,
          (resolveData) => {
            const { context, request, contextInfo } = resolveData;
            const issuer = contextInfo?.issuer;
            const redirected =
              (compilationState &&
                registryRedirect(compilationState, context, request, issuer)) ||
              pyramidI18nRedirect(context, request, issuer);

            if (redirected) {
              resolveData.request = redirected;
            }
          }
        );
      }
    );
  }

  return { apply };
}

export const registryReplacementPlugin = createRegistryReplacementPlugin();

function scanLocales(pkg: string, subpath = ""): Record<string, LocaleInfo> {
  const root = require.resolve(pkg + "/package.json");
  const pattern = path.resolve(root, "..", subpath, "locale/*.js");
  const result: Record<string, LocaleInfo> = {};
  for (const filename of globSync(pattern)) {
    const m = filename.match(/\/([a-z]{2}(?:[-_][a-z]{2})?)\.js$/i);
    if (m) {
      const original = m[1];
      const key = original.replace("_", "-").toLowerCase();
      result[key] = { key, original, filename };
    }
  }
  return result;
}

const DEFAULT_COUNTRY_FOR_LANGUAGE: Record<string, string> = {
  en: "us",
  cs: "cz",
};

function lookupLocale(
  key: string,
  map: Record<string, LocaleInfo>
): LocaleInfo {
  const m = key.match(/^(\w+)-(\w+)$/);
  const [lang, cnt] = m ? [m[1], m[2]] : [key, undefined];

  const test: string[] = [];

  if (cnt) {
    test.push(`${lang}-${cnt}`);
  } else {
    const cfl = DEFAULT_COUNTRY_FOR_LANGUAGE[lang];
    test.push(cfl ? `${lang}-${cfl}` : `${lang}-${lang}`);
  }

  test.push(lang);

  for (const c of test) {
    const m = map[c];
    if (m) return m;
  }

  if (key !== "en") return lookupLocale("en", map);

  throw "Locale 'en' not found!";
}

const antdLocales = scanLocales("antd", "es");
const dayjsLocales = scanLocales("dayjs");

const jsrealmPackageJson = require.resolve("@nextgisweb/jsrealm/package.json");
const i18nCompDir = path.resolve(jsrealmPackageJson, "../i18n/comp");
const i18nLangDir = path.resolve(jsrealmPackageJson, "../i18n/lang");

const gettextReexport = [];
for (const p of ["", "n", "p", "np"]) {
  for (const s of ["", "f"]) {
    gettextReexport.push(`${p}gettext${s}`);
  }
}

for (const comp of Object.keys(config.env.components)) {
  const code = [
    'import { domain as domainFactory } from "@nextgisweb/pyramid/i18n/gettext";\n',
    `const domain = domainFactory("${comp}");\n`,
    "export const {",
    ...gettextReexport.map((i) => `  ${i},`),
    "} = domain;\n",
    "export default domain;",
  ];
  const fn = path.join(i18nCompDir, `${comp}.inc.ts`);
  fs.writeFileSync(fn, code.join("\n") + "\n");
}

for (const { code: lang, nplurals, plural } of config.i18n.languages) {
  const antd = lookupLocale(lang, antdLocales);
  const dayjs = lookupLocale(lang, dayjsLocales);

  const pofiles: string[] = [];
  Object.values(config.env.components).forEach((path) => {
    pofiles.push(...globSync(path + `/locale/${lang}.po`));
  });

  if (config.i18n.external) {
    pofiles.push(
      ...globSync(config.i18n.external + `/*/*/${lang}.po`).filter((fn) => {
        const comp = path.basename(path.dirname(fn));
        return comp in config.env.components;
      })
    );
  }

  const code = [
    "/* eslint-disable eqeqeq */",
    "/* eslint-disable @typescript-eslint/no-unused-vars */",
    "/* eslint-disable prettier/prettier */",
    `import { default as antd } from "${antd.filename}";`,
    `import dayjs from "@nextgisweb/gui/dayjs";`,
    `import "${dayjs.filename}";\n`,
    ...pofiles.map((fn) => `import "${path.resolve(fn)}";`),
    "",
    `dayjs.locale("${dayjs.original}");`,
    `ngwConfig.plurals = [${nplurals}, (n) => Number(${plural})];`,
    "export { antd }",
  ];
  const fn = path.join(i18nLangDir, `${lang}.inc.ts`);
  fs.writeFileSync(fn, code.join("\n") + "\n");
}

export const sharedIconIds: Record<string, string> = {};
const iconsCollection: string[] = [];
const iconTypeDefs: string[] = [];

for (const [comp, compDir] of Object.entries(config.env.components)) {
  const iconDir = path.resolve(compDir, "icon");
  if (!fs.existsSync(iconDir)) continue;

  const mod = ["@nextgisweb", comp.replace("_", "-"), "icon", "*"].join("/");
  for (const _ of globSync("**/*.svg", {
    cwd: iconDir,
    absolute: true,
  })) {
    iconTypeDefs.push(mod);
    break;
  }
}

for (const [collection, ...rest] of config.jsrealm.icons) {
  const suf = rest.filter((i): i is string => !!i);
  if (collection in COLLECTIONS) {
    iconsCollection.push(`@nextgisweb/icon/${collection}/${suf}`);
  } else {
    const compDir = path.resolve(config.env.components[collection]);
    const fn = path.join(compDir, "icon", ...suf) + ".svg";

    // Icon ID generation must match Python implementation in nextgisweb.jsrealm.icon!
    const id = `icon-${collection}-${suf.map((i) => i.replace("/", "-")).join("-")}`;

    sharedIconIds[fn] = id;
  }
}

fs.writeFileSync(
  path.join(__dirname, "icon.inc.ts"),
  Object.keys(sharedIconIds)
    .concat(iconsCollection)
    .map((i) => `import "${i}";`)
    .join("\n") + "\n"
);

fs.writeFileSync(
  path.join(__dirname, "../icon/comp.inc.d.ts"),
  iconTypeDefs
    .map((m) => {
      return [
        `declare module "${m}" {`,
        `  import type { IconComponent } from "@nextgisweb/icon";\n`,
        `  const value: IconComponent;`,
        `  export = value;`,
        `}\n`,
      ].join("\n");
    })
    .join("\n")
);
