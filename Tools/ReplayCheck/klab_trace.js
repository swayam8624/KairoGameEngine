// Export the authoritative defense state after each simulation tick.
'use strict';
const fs = require('node:fs');
const lab = require('../WebLab/runtime.js');

const exportTrace = lab.defenseTrace;

if (require.main === module) {
  try {
    const [input,output,...extra] = process.argv.slice(2);
    if (!input || !output || extra.length) throw new Error('Usage: node klab_trace.js input.klab output.jsonl');
    const info = fs.statSync(input);
    if (!info.isFile() || info.size > 16384) throw new Error('Choose a .klab file up to 16 KiB.');
    const trace = exportTrace(fs.readFileSync(input,'utf8'));
    fs.writeFileSync(output,trace,{flag:'wx',mode:0o600});
  } catch (error) {
    console.error('Trace failed. Check the defense input and supply a new output path.');
    process.exitCode = 1;
  }
}
module.exports = {exportTrace};
