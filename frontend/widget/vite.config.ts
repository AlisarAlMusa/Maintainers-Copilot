import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [react()],
  build: {
    outDir: "public",
    emptyOutDir: false, // keep widget-loader.js alongside
    rollupOptions: {
      input: {
        app: "src/main.tsx",
      },
      output: {
        entryFileNames: "widget-bundle.js",
        chunkFileNames: "widget-[name].js",
        assetFileNames: "widget-[name].[ext]",
      },
    },
    cssCodeSplit: false,
  },
  server: {
    port: 5173,
  },
});
