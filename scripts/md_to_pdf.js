const fs = require("fs");
const path = require("path");
const { spawnSync } = require("child_process");

const [,, inputPath, outputPath] = process.argv;

if (!inputPath || !outputPath) {
  console.error("Usage: node scripts/md_to_pdf.js <input.md> <output.pdf>");
  process.exit(1);
}

const absoluteInput = path.resolve(inputPath);
const absoluteOutput = path.resolve(outputPath);
const htmlOutput = absoluteOutput.replace(/\.pdf$/i, ".html");
const markdown = fs.readFileSync(absoluteInput, "utf8");

function escapeHtml(value) {
  return value
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function slugify(value) {
  return value
    .toLowerCase()
    .replace(/`([^`]+)`/g, "$1")
    .replace(/[*_[\]()]/g, "")
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-|-$/g, "");
}

function inline(value) {
  let out = escapeHtml(value);
  out = out.replace(/`([^`]+)`/g, "<code>$1</code>");
  out = out.replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");
  out = out.replace(/\*([^*]+)\*/g, "<em>$1</em>");
  out = out.replace(/\[([^\]]+)\]\((#[^)]+)\)/g, '<a href="$2">$1</a>');
  return out;
}

function splitTableRow(line) {
  return line.trim().replace(/^\|/, "").replace(/\|$/, "").split("|").map((cell) => cell.trim());
}

function isSeparator(line) {
  return /^\|?\s*:?-{3,}:?\s*(\|\s*:?-{3,}:?\s*)+\|?\s*$/.test(line);
}

const lines = markdown.split(/\r?\n/);
const html = [];
let paragraph = [];
let list = null;
let code = null;

function closeParagraph() {
  if (!paragraph.length) return;
  html.push(`<p>${inline(paragraph.join(" "))}</p>`);
  paragraph = [];
}

function closeList() {
  if (!list) return;
  html.push(`</${list}>`);
  list = null;
}

function closeBlocks() {
  closeParagraph();
  closeList();
}

for (let i = 0; i < lines.length; i += 1) {
  const line = lines[i];

  if (code) {
    if (line.startsWith("```")) {
      html.push(`<pre><code class="language-${escapeHtml(code.lang)}">${escapeHtml(code.lines.join("\n"))}</code></pre>`);
      code = null;
    } else {
      code.lines.push(line);
    }
    continue;
  }

  const fence = line.match(/^```(\w+)?\s*$/);
  if (fence) {
    closeBlocks();
    code = { lang: fence[1] || "text", lines: [] };
    continue;
  }

  if (!line.trim()) {
    closeBlocks();
    continue;
  }

  if (/^---+\s*$/.test(line)) {
    closeBlocks();
    html.push("<hr>");
    continue;
  }

  const heading = line.match(/^(#{1,6})\s+(.+)$/);
  if (heading) {
    closeBlocks();
    const level = heading[1].length;
    const text = heading[2].trim();
    html.push(`<h${level} id="${slugify(text)}">${inline(text)}</h${level}>`);
    continue;
  }

  if (line.trim().startsWith("|") && lines[i + 1] && isSeparator(lines[i + 1])) {
    closeBlocks();
    const headers = splitTableRow(line);
    i += 2;
    const rows = [];
    while (i < lines.length && lines[i].trim().startsWith("|")) {
      rows.push(splitTableRow(lines[i]));
      i += 1;
    }
    i -= 1;
    html.push("<table><thead><tr>");
    headers.forEach((cell) => html.push(`<th>${inline(cell)}</th>`));
    html.push("</tr></thead><tbody>");
    rows.forEach((row) => {
      html.push("<tr>");
      row.forEach((cell) => html.push(`<td>${inline(cell)}</td>`));
      html.push("</tr>");
    });
    html.push("</tbody></table>");
    continue;
  }

  const unordered = line.match(/^\s*[-*]\s+(.+)$/);
  const ordered = line.match(/^\s*\d+\.\s+(.+)$/);
  if (unordered || ordered) {
    closeParagraph();
    const tag = ordered ? "ol" : "ul";
    if (list && list !== tag) closeList();
    if (!list) {
      list = tag;
      html.push(`<${tag}>`);
    }
    html.push(`<li>${inline((unordered || ordered)[1])}</li>`);
    continue;
  }

  paragraph.push(line.trim());
}

closeBlocks();

const document = `<!doctype html>
<html>
<head>
  <meta charset="utf-8">
  <title>${escapeHtml(path.basename(inputPath))}</title>
  <style>
    @page { size: A4; margin: 18mm 15mm; }
    * { box-sizing: border-box; }
    body {
      color: #172033;
      font: 13px/1.55 -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
      max-width: 920px;
      margin: 0 auto;
      background: white;
    }
    h1, h2, h3, h4 { color: #0f172a; line-height: 1.22; margin: 1.35em 0 0.45em; page-break-after: avoid; }
    h1 { font-size: 28px; border-bottom: 2px solid #d8dee9; padding-bottom: 10px; margin-top: 0; }
    h2 { font-size: 21px; border-bottom: 1px solid #e5e7eb; padding-bottom: 5px; }
    h3 { font-size: 16px; }
    p { margin: 0 0 0.8em; }
    a { color: #0b5cad; text-decoration: none; }
    hr { border: 0; border-top: 1px solid #d8dee9; margin: 18px 0; }
    ul, ol { margin: 0 0 0.9em 1.35em; padding: 0; }
    li { margin: 0.25em 0; }
    table { width: 100%; border-collapse: collapse; margin: 12px 0 18px; page-break-inside: auto; }
    tr { page-break-inside: avoid; }
    th, td { border: 1px solid #d8dee9; padding: 6px 8px; vertical-align: top; }
    th { background: #f4f7fb; color: #111827; font-weight: 650; }
    code {
      font-family: "SFMono-Regular", Consolas, "Liberation Mono", monospace;
      font-size: 0.92em;
      background: #f4f7fb;
      border: 1px solid #e3e8f0;
      border-radius: 4px;
      padding: 0.08em 0.25em;
    }
    pre {
      background: #0f172a;
      color: #e5edf7;
      border-radius: 7px;
      padding: 12px 14px;
      margin: 12px 0 18px;
      white-space: pre-wrap;
      overflow-wrap: anywhere;
      page-break-inside: avoid;
    }
    pre code { background: transparent; border: 0; padding: 0; color: inherit; font-size: 11px; }
  </style>
</head>
<body>
${html.join("\n")}
</body>
</html>`;

fs.writeFileSync(htmlOutput, document);

const chromePath = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome";
const result = spawnSync(chromePath, [
  "--headless",
  "--disable-gpu",
  "--no-first-run",
  "--print-to-pdf-no-header",
  `--print-to-pdf=${absoluteOutput}`,
  `file://${htmlOutput}`,
], { encoding: "utf8" });

if (result.status !== 0) {
  process.stderr.write(result.stderr || result.stdout);
  process.exit(result.status || 1);
}

console.log(`Wrote ${absoluteOutput}`);
console.log(`Intermediate HTML: ${htmlOutput}`);
