/**
 * Offline Markdown + syntax highlighting + KaTeX math renderer.
 * Protects code blocks and LaTeX math from Markdown mangling,
 * sanitizes HTML with DOMPurify, then highlights code blocks.
 */

function extractMathAndProtectCode(source) {
  const codePlaceholders = [];
  const mathItems = [];

  // 1. Temporarily mask fenced and inline code so `$` inside code is untouched.
  let text = source.replace(/(```[\s\S]*?```|`[^`\n]+`)/g, (match) => {
    const idx = codePlaceholders.push(match) - 1;
    return `@@CODE_BLOCK_${idx}@@`;
  });

  // 2. Extract block math $$...$$
  text = text.replace(/\$\$([\s\S]+?)\$\$/g, (_m, expr) => {
    const idx = mathItems.push({ expr: expr.trim(), displayMode: true }) - 1;
    return `@@MATH_BLOCK_${idx}@@`;
  });

  // 3. Extract inline math $...$ (avoiding escaped \$ and empty $$)
  text = text.replace(/(?<!\\)\$([^\n$]+?)(?<!\\)\$/g, (_m, expr) => {
    const trimmed = expr.trim();
    if (!trimmed) {
      return _m;
    }
    const idx = mathItems.push({ expr: trimmed, displayMode: false }) - 1;
    return `@@MATH_BLOCK_${idx}@@`;
  });

  // 4. Restore masked code so marked renders it normally.
  text = text.replace(
    /@@CODE_BLOCK_(\d+)@@/g,
    (_m, idx) => codePlaceholders[Number(idx)],
  );

  return { text, mathItems };
}

function renderLatex(expr, displayMode) {
  if (typeof window.katex !== "undefined") {
    return window.katex.renderToString(expr, {
      displayMode,
      throwOnError: false,
      strict: "ignore",
    });
  }
  const escaped = expr
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;");
  return displayMode ? `<pre>$$${escaped}$$</pre>` : `<code>$${escaped}$</code>`;
}

export function renderMarkdownInto(element, markdownText) {
  const raw = markdownText || "";
  if (!raw.trim()) {
    element.innerHTML =
      '<p class="editor-hint"><em>Пусто — введите текст в формате Markdown...</em></p>';
    return;
  }

  const { text, mathItems } = extractMathAndProtectCode(raw);

  let html;
  if (typeof window.marked !== "undefined") {
    html = window.marked.parse(text, { gfm: true, breaks: true });
  } else {
    html = `<p>${text.replaceAll("<", "&lt;")}</p>`;
  }

  if (
    typeof window.DOMPurify !== "undefined" &&
    typeof window.DOMPurify.sanitize === "function"
  ) {
    html = window.DOMPurify.sanitize(html);
  }

  html = html.replace(/@@MATH_BLOCK_(\d+)@@/g, (_m, idx) => {
    const item = mathItems[Number(idx)];
    return item ? renderLatex(item.expr, item.displayMode) : "";
  });

  element.innerHTML = html;

  if (typeof window.hljs !== "undefined") {
    element.querySelectorAll("pre code").forEach((block) => {
      window.hljs.highlightElement(block);
    });
  }
}
