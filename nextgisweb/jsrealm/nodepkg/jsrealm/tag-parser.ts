import * as fs from "node:fs";
import { createRequire } from "node:module";

const require = createRequire(import.meta.url);

type ParsedEntry = {
  type: string;
  [key: string]: string | undefined;
};

type DoctrineTag = {
  title: string;
  description?: string;
};

const doctrine = require("doctrine") as {
  parse(
    jsdoc: string,
    options: { unwrap: boolean; tags: string[] }
  ): { tags: DoctrineTag[] };
};

export default function tagParser(fn: string): ParsedEntry | undefined {
  const body = fs.readFileSync(fn, "utf8");

  // Tags are only recognized in the comments preceding any code. The sticky
  // flag stops matching at the first character which isn't a comment.
  const headerComment = /\s*(\/\/.*|\/\*[\s\S]*?\*\/)/y;

  let match;
  while ((match = headerComment.exec(body))) {
    const comment = match[1];
    if (!comment.startsWith("/**")) continue;

    const payload = doctrine.parse(comment, {
      unwrap: true,
      tags: ["entrypoint", "testentry", "registry", "plugin"],
    });
    for (const { title: type, description } of payload.tags) {
      const result: ParsedEntry = { type };
      const value = description?.split("\n")[0].trim();
      if (value) result[type] = value;
      return result;
    }
  }
}
