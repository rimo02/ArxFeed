import { defineConfig } from "@playwright/test";
export default defineConfig({
  timeout: 60000,
  use: {
    baseURL: "http://localhost:3000",
    channel: process.env.CHROME || undefined,
  },
  projects: [
    { name: "desktop", use: { viewport: { width: 1440, height: 900 } } },
    {
      name: "mobile",
      use: { viewport: { width: 390, height: 844 }, hasTouch: true },
    },
  ],
});
