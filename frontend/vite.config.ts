import { defineConfig } from "vite";

const apiTarget = process.env.QUANT_API_TARGET ?? "http://127.0.0.1:8000";
const proxy = { "/api": apiTarget };

export default defineConfig({
  server: { proxy },
  preview: { proxy },
});
