import { randomBytes } from "node:crypto";
import { defineConfig } from "@playwright/test";

const browserName = process.env.AGENCYFLOW_BROWSER === "firefox" ? "firefox" : process.env.AGENCYFLOW_BROWSER === "webkit" ? "webkit" : "chromium";

export default defineConfig({
  testDir: "./e2e",
  expect: {timeout: 15_000},
  workers: 1,
  use: {
    baseURL: "http://127.0.0.1:5173",
    browserName,
    launchOptions: browserName === "chromium" ? { executablePath: process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE } : {},
  },
  webServer: [
    {
      command: ".venv/bin/python tests/fixtures/oidc_provider.py",
      cwd: "..",
      timeout: 150_000,
      url: "http://127.0.0.1:8765/.well-known/openid-configuration",
    },
    {
      command: ".venv/bin/python manage.py migrate --noinput && .venv/bin/python manage.py runserver 127.0.0.1:8000 --noreload",
      cwd: "..",
      timeout: 150_000,
      url: "http://127.0.0.1:8000/login/",
      env: {
        DJANGO_DEBUG: "1",
        DB_ENGINE: "sqlite",
        SANDBOX_LEDGER_ENABLED: "1",
        SANDBOX_COMMUNICATIONS_ENABLED: "1",
        CONNECTOR_ENCRYPTION_KEY: randomBytes(32).toString("base64url") + "=",
        AUTHLIB_INSECURE_TRANSPORT: "1",
        OIDC_DISCOVERY_URL: "http://127.0.0.1:8765/.well-known/openid-configuration",
        OIDC_ISSUER: "http://127.0.0.1:8765",
        OIDC_CLIENT_ID: "agencyflow-browser-fixture",
        OIDC_CLIENT_SECRET: "fixture-not-a-production-secret",
        OIDC_REDIRECT_URI: "http://127.0.0.1:5173/auth/oidc/callback/",
        OIDC_MFA_ACR: "fixture-mfa",
      },
    },
    {
      command: "npm run dev -- --host 127.0.0.1 --strictPort",
      timeout: 150_000,
      url: "http://127.0.0.1:5173/workspace-app/",
    },
  ],
});
