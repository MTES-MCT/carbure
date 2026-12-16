import { defineConfig } from "i18next-cli"
import { existsSync, readFileSync } from "node:fs"

export default defineConfig({
  locales: ["fr", "en"],
  extract: {
    input: ["./src/**/*.{ts,tsx}"],
    ignore: ["./src/**/__test__/**"],
    output: "public/locales/{{language}}/{{namespace}}.json",
    keySeparator: false,
    nsSeparator: false,
    sort: false,
    // Keep hand-translated and dynamically referenced entries when extraction
    // cannot resolve their keys. Unused entries can be removed explicitly.
    removeUnusedKeys: false,
    // A new plural entry must inherit a translated base entry rather than
    // shadowing it with French text. Otherwise use the source key as before.
    defaultValue: (key, namespace, locale, value) => {
      const pluralBase = key.replace(/_(zero|one|two|few|many|other)$/, "")
      const baseKey = value === pluralBase ? pluralBase : key
      const path = `public/locales/${locale}/${namespace}.json`
      const translations = existsSync(path)
        ? JSON.parse(readFileSync(path, "utf8"))
        : {}
      return translations[baseKey] ?? baseKey
    },
    // Match the application's Trans rendering configuration.
    transKeepBasicHtmlNodesFor: ["b", "i"],
    // These catalogs are maintained separately from frontend extraction.
    ignoreNamespaces: [
      "*_old",
      "backend_inputs",
      "biofuels",
      "countries",
      "errors",
      "errors-api",
      "feedstocks",
      "fields",
      "materials",
    ],
  },
})
