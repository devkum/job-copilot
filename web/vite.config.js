// How the screens are built. "npm run build" turns the files in src into plain files in dist, which the app serves.
// "npm run dev" shows changes the moment you save a file. The Python app has to be running too.
import { createHash } from "node:crypto";
import { readdirSync, readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// Leaves a note in dist of which source files it was built from. tests/test_screens.py compares the two, so
// a change in src that was never built can't slip through.
function noteWhatWasBuilt() {
  return {
    name: "note-what-was-built",
    apply: "build",
    closeBundle() {
      const files = readdirSync("src", { recursive: true, withFileTypes: true })
        .filter((entry) => entry.isFile())
        .map((entry) => join(entry.parentPath, entry.name).replaceAll("\\", "/"))
        .sort();
      const lines = files.map((file) => {
        const text = readFileSync(file, "utf8").replaceAll("\r\n", "\n");
        return `${createHash("sha256").update(text).digest("hex").slice(0, 16)} ${file}`;
      });
      writeFileSync("dist/built-from.txt", lines.join("\n") + "\n");
    },
  };
}

export default defineConfig({
  plugins: [react(), noteWhatWasBuilt()],
  // Keeps light-dark() in style.css as it is. The rewrite for older browsers ignores the choice made in Settings.
  build: { cssTarget: ["chrome123", "edge123", "firefox120", "safari17.5"] },
  server: {
    proxy: {
      "/api": { target: "http://localhost:8600", headers: { origin: "http://localhost:8600" }, changeOrigin: true },
    },
  },
});
