(function () {
  'use strict';
  const config = document.querySelector('[data-td-mermaid-config]');
  if (!config || !window.OinkDiagrams) return;
  const asset = JSON.parse(config.textContent);
  const params = {{ with .Site.Params.mermaid }}{{ . | jsonify | safeJS }}{{ else }}{}{{ end }};
  let enginePromise;
  let sequence = 0;
  function engine() {
    if (!enginePromise) enginePromise = new Promise((resolve, reject) => {
      const script = document.createElement('script');
      script.src = asset.src;
      if (asset.integrity) { script.integrity = asset.integrity; script.crossOrigin = 'anonymous'; }
      // The v13 bundle takes about 17 s to transfer at 1 Mbps with gzip.
      const timer = setTimeout(() => { script.remove(); reject(new Error('Mermaid loading timed out')); }, 20_000);
      script.onload = () => {
        clearTimeout(timer);
        window.mermaid ? resolve(window.mermaid) : reject(new Error('Mermaid did not initialize'));
      };
      script.onerror = () => { clearTimeout(timer); reject(new Error('Mermaid could not be loaded')); };
      document.head.append(script);
    });
    return enginePromise;
  }
  function norm(keys, input) {
    const result = {};
    const lowerMap = {};
    for (const [k, v] of Object.entries(input || {})) lowerMap[k.toLowerCase()] = v;
    for (const key of Object.keys(keys)) {
      const val = lowerMap[key.toLowerCase()];
      if (val === undefined || keys[key] === 'removed') continue;
      // Only the hand-drawn plugin still claims a v12 look alias.
      if (key === 'look' && val !== 'handDrawn') continue;
      if (typeof keys[key] === 'object' && val && typeof val === 'object' && !Array.isArray(val)) {
        result[key] = norm(keys[key], val);
      } else {
        result[key] = val;
      }
    }
    return result;
  }
  async function render(source, dark, position) {
    const api = await engine();
    // The hand-drawn plugin owns these two options outside the core schema.
    const settings = norm({ ...window.OinkMermaidKeys, handDrawn: 0, handDrawnSeed: 0 }, params);
    // Mermaid 13 moved the v12 default palettes into named classic themes.
    settings.layout ??= 'dagre';
    settings.theme ??= 'classic';
    settings.startOnLoad = false;
    if (dark) {
      settings.theme = settings.theme === 'classic' ? 'classic-dark' : 'dark';
      settings.themeVariables = Object.assign({ edgeLabelBackground: '#404040' }, settings.themeVariables || {});
    }
    api.initialize(settings);
    const output = await api.render('td-mermaid-' + (++sequence), source);
    const container = document.createElement('div');
    container.innerHTML = output.svg;
    const svg = container.querySelector('svg');
    if (!svg) throw new Error('Mermaid returned no SVG');
    // A titleless Mermaid 13 SVG has role="img" but no accessible name.
    // Keep the author's accTitle and use a stable ordinal across redraws.
    if (!svg.hasAttribute('aria-labelledby') && !svg.getAttribute('aria-label')?.trim() &&
        !svg.querySelector(':scope > title')?.textContent.trim()) {
      svg.setAttribute('aria-label', {{ T "ui_diagram_picture" | jsonify | safeJS }} + ' ' + position);
    }
    const box = svg.viewBox.baseVal;
    return { node: svg, svg: output.svg, width: box.width || parseFloat(svg.getAttribute('width')) || 640,
      height: box.height || parseFloat(svg.getAttribute('height')) || 480, bind: output.bindFunctions };
  }
  document.querySelectorAll('.td-diagram--mermaid').forEach((block, index) => {
    const source = JSON.parse(block.querySelector('[data-td-diagram-source]').textContent);
    window.OinkDiagrams.register({ kind: 'mermaid', block, source,
      render: (text, dark) => render(text, dark, index + 1),
      stage: block.querySelector('[data-td-diagram-stage]'), pre: block.querySelector('pre') });
  });
})();
