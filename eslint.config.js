// @ts-check
// Lints the website's TypeScript (site/): the build, the page script and the
// demos. `pnpm lint`. The skill's Python scripts are checked by
// `pnpm lint:python` (byte-compiled, so a syntax error fails CI).
import eslint from "@eslint/js";
import prettier from "eslint-config-prettier";
import reactHooks from "eslint-plugin-react-hooks";
import { defineConfig, globalIgnores } from "eslint/config";
import globals from "globals";
import tseslint from "typescript-eslint";

export default defineConfig(
  // Built output, and the Stageshow kit, vendored as published.
  globalIgnores(["**/dist/", "site/stageshow/", "node_modules/"]),
  eslint.configs.recommended,
  tseslint.configs.strictTypeChecked,
  tseslint.configs.stylisticTypeChecked,
  {
    languageOptions: {
      parserOptions: {
        projectService: {
          allowDefaultProject: ["eslint.config.js"],
        },
        tsconfigRootDir: import.meta.dirname,
      },
    },
  },
  {
    files: [
      "site/build.ts",
      "site/seo.ts",
      "site/a11y.mts",
      "site/brand/**/*.mts",
      "eslint.config.js",
      ".github/release-version.ts",
    ],
    languageOptions: { globals: globals.node },
  },
  {
    files: ["site/script.mts", "site/demos/**/*.{ts,tsx}"],
    languageOptions: { globals: globals.browser },
  },
  {
    files: ["site/demos/**/*.{ts,tsx}"],
    extends: [reactHooks.configs.flat["recommended-latest"]],
  },
  // Formatting is Prettier's job; this turns off every rule that disagrees.
  prettier,
);
