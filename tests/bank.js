// Prints every fixed-text question exactly as the browser sees it, by evaluating
// the BLOCKS object itself. Used to check the Python reader against the real thing.
const fs = require('fs'), path = require('path'), vm = require('vm');
const src = fs.readFileSync(path.join(__dirname, '..', 'script.js'), 'utf8');
const start = src.indexOf('const BLOCKS');
const body = src.slice(src.indexOf('{', start), src.indexOf('\n};', start) + 2);
// Generated questions refer to functions defined elsewhere; stand-ins are enough here.
const names = [...new Set(body.match(/\b_gen\w+/g) || [])];
const scope = Object.fromEntries(names.map(n => [n, () => null]));
const blocks = vm.runInNewContext('(' + body + ')', scope);
const out = [];
for (const [block, b] of Object.entries(blocks))
  for (const [lecture, qs] of Object.entries(b.lectures))
    for (const q of qs) if (Array.isArray(q)) out.push({ block, lecture, q });
console.log(JSON.stringify(out));
