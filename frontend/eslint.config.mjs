import { defineConfig, globalIgnores } from "eslint/config";
import nextVitals from "eslint-config-next/core-web-vitals";
import nextTs from "eslint-config-next/typescript";

const eslintConfig = defineConfig([
  ...nextVitals,
  ...nextTs,
  globalIgnores([
    ".next/**",
    ".next-e2e/**",
    "out/**",
    "build/**",
    "test-results/**",
    "playwright-report/**",
    "next-env.d.ts",
  ]),
  {
    rules: {
      "@typescript-eslint/no-unused-vars": [
        "error",
        { argsIgnorePattern: "^_", varsIgnorePattern: "^_" },
      ],
      "@typescript-eslint/consistent-type-imports": "error",
      "no-console": ["warn", { allow: ["warn", "error"] }],
      // Synthetic fixtures must never reach real application code paths.
      "no-restricted-imports": [
        "error",
        {
          patterns: [
            {
              group: ["@/features/results/fixtures/*", "**/fixtures/synthetic"],
              message:
                "Synthetic fixtures are only allowed in isolated developer previews (src/app/dev/**).",
            },
          ],
        },
      ],
    },
  },
  {
    files: ["src/app/dev/**"],
    rules: { "no-restricted-imports": "off" },
  },
]);

export default eslintConfig;
