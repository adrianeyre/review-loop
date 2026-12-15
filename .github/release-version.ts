// A semantic-release plugin that writes the next version into package.json.
// It stands in for @semantic-release/npm, which runs `npm version` and fails:
// devEngines in package.json names pnpm as the package manager, so npm
// refuses to run here. Nothing is published (the package is private), so
// bumping the version is all the release needs. .releaserc.json loads it.

import { readFile, writeFile } from "node:fs/promises";
import { join } from "node:path";

interface PrepareContext {
  cwd: string;
  nextRelease: { version: string };
  logger: { log: (message: string) => void };
}

/** Sets `version` in package.json, keeping its two-space indent and final newline. */
export async function prepare(
  _pluginConfig: unknown,
  { cwd, nextRelease, logger }: PrepareContext,
): Promise<void> {
  const path = join(cwd, "package.json");
  const pkg = JSON.parse(await readFile(path, "utf8")) as Record<
    string,
    unknown
  >;
  pkg["version"] = nextRelease.version;
  await writeFile(path, `${JSON.stringify(pkg, null, 2)}\n`);
  logger.log(`Wrote version ${nextRelease.version} to package.json`);
}
