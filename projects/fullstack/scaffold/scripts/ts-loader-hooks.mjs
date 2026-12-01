import path from "node:path";
import { pathToFileURL } from "node:url";

const DIST_SRC = path.resolve(path.dirname(new URL(import.meta.url).pathname), "../frontend/dist/src");

export async function resolve(specifier, context, nextResolve) {
  if (specifier.startsWith("@/")) {
    let rel = specifier.slice(2);
    if (!rel.endsWith(".js") && !rel.endsWith(".mjs")) {
      rel = `${rel}.js`;
    }
    const target = pathToFileURL(path.join(DIST_SRC, rel)).href;
    return nextResolve(target, context);
  }
  return nextResolve(specifier, context);
}
