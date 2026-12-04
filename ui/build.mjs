import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import * as esbuild from "esbuild";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const distDir = path.join(__dirname, "dist");
fs.mkdirSync(distDir, { recursive: true });

async function buildSingleHtml(entryFile, title, outFile, faviconSvgPath = null) {
  const res = await esbuild.build({
    entryPoints: [path.join(__dirname, "src", entryFile)],
    bundle: true,
    format: "esm",
    minify: true,
    write: false,
    target: ["es2022"],
    loader: {
      ".svg": "text",
      ".png": "dataurl",
    },
  });

  let faviconTag = "";
  if (faviconSvgPath && fs.existsSync(faviconSvgPath)) {
    const rawSvg = fs.readFileSync(faviconSvgPath, "utf-8").trim();
    faviconTag = `\n<link rel="icon" type="image/svg+xml" href="data:image/svg+xml,${encodeURIComponent(rawSvg)}" />`;
  }

  const jsCode = res.outputFiles[0].text.replaceAll("</script>", "<\\/script>");
  const html = `<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>${title}</title>${faviconTag}
</head>
<body>
<div id="app"></div>
<script type="module">
${jsCode}
</script>
</body>
</html>
`;
  const target = path.join(distDir, outFile);
  fs.writeFileSync(target, html, "utf-8");
  console.log(`Built ${outFile} (${Buffer.byteLength(html, "utf-8")} bytes)`);
}

const crewIconPath = path.join(__dirname, "src", "bridge-dashboard", "assets", "brand", "crew-app-icon.svg");
await buildSingleHtml("sidebar.ts", "Codex Status", "sidebar.html");
await buildSingleHtml("dashboard.ts", "Codex Monitor", "dashboard.html");
await buildSingleHtml("bridge-dashboard/index.ts", "Crew", "bridge-dashboard.html", crewIconPath);
