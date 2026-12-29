import { spawn } from 'node:child_process';
import { existsSync } from 'node:fs';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

export const name = 'bedrock-mimodel-bridge';
export const inject = ['tools'];

const root = dirname(fileURLToPath(import.meta.url));
const backend = join(root, 'python', 'b2m_cli.py');
let cachedPython;

function run(executable, args, { signal, maxBuffer = 24 * 1024 * 1024, parseJson = true } = {}) {
  return new Promise((resolvePromise, reject) => {
    const child = spawn(executable, args, {
      cwd: root,
      windowsHide: true,
      signal,
      stdio: ['ignore', 'pipe', 'pipe'],
    });
    const stdout = [];
    const stderr = [];
    let total = 0;
    child.stdout.on('data', chunk => {
      total += chunk.length;
      if (total > maxBuffer) child.kill();
      else stdout.push(chunk);
    });
    child.stderr.on('data', chunk => stderr.push(chunk));
    child.on('error', reject);
    child.on('close', (code, sig) => {
      const out = Buffer.concat(stdout).toString('utf8').trim();
      const err = Buffer.concat(stderr).toString('utf8').trim();
      if (total > maxBuffer) return reject(new Error('Converter output exceeded the size limit.'));
      if (code !== 0) {
        let detail = err;
        try { detail = JSON.parse(err.trim().split(/\r?\n/).at(-1)).error || err; } catch {}
        return reject(new Error(detail || `Converter exited with code ${code}${sig ? ` (${sig})` : ''}`));
      }
      if (!parseJson) return resolvePromise(out);
      try { resolvePromise(JSON.parse(out)); }
      catch { reject(new Error(`Converter returned invalid JSON: ${out.slice(0, 500)}`)); }
    });
  });
}

async function getPython(config = {}) {
  if (cachedPython) return cachedPython;
  const candidates = [
    config.pythonPath,
    process.env.B2M_PYTHON,
    'D:/GPT-SoVITS/venv/Scripts/python.exe',
    'python',
    'python3',
    'py',
  ].filter(Boolean);
  const failures = [];
  for (const candidate of candidates) {
    const args = ['-c', 'import PIL; print(PIL.__version__)'];
    if (candidate === 'py') args.unshift('-3');
    try {
      const version = await run(candidate, args, { timeout: 15000, parseJson: false });
      cachedPython = candidate;
      return candidate;
    } catch (error) {
      failures.push(`${candidate}: ${error.code || error.message}`);
    }
  }
  throw new Error(
    `No Python interpreter with Pillow was found. Set pythonPath in the plugin config or B2M_PYTHON. Tried: ${failures.join('; ')}`
  );
}

function pythonArgs(candidate, args) {
  return candidate === 'py' ? ['-3', '-X', 'utf8', backend, ...args] : ['-X', 'utf8', backend, ...args];
}

const text = (_args, value) => [{ type: 'text', text: JSON.stringify(value, null, 2) }];

export function apply(ctx, config = {}) {
  ctx.tools.register({
    name: 'b2m_inspect',
    description:
      'Inspect an unencrypted Bedrock JSON, Blockbench .bbmodel, resource ZIP/folder, or .ysm only to reject protected payloads. Reports models, cube/part counts, UV type (per-face vs box), rotations, and warnings before conversion. Read-only.',
    parameters: {
      type: 'object',
      additionalProperties: false,
      required: ['source'],
      properties: {
        source: { type: 'string', description: 'Absolute path to a Bedrock JSON/BBModel, unzipped pack directory, or resource ZIP.' },
      },
    },
    output: { schema: { type: 'object', additionalProperties: true }, render: text },
    isConcurrencySafe: () => true,
    timeoutMs: 30000,
    async execute(args, exec) {
      const python = await getPython(config);
      return run(python, pythonArgs(python, ['inspect', '--source', args.source]), { signal: exec.signal });
    },
  });
  ctx.tools.register({
    name: 'b2m_convert',
    description:
      'Convert one cube-based per-face/Box UV Bedrock or Blockbench model to a static Mine-imator bundle in a NEW directory. Uses per-cube non-deduplicating pixel sampling (preserves independent layered detail) and corrects multi-axis rotations for Mine-imator. Returns counts, atlas coverage, hash and report. Encrypted YSM, animations, polygon meshes, and non-cube shapes are unsupported; never overwrites.',
    parameters: {
      type: 'object',
      additionalProperties: false,
      required: ['source', 'output'],
      properties: {
        source: { type: 'string', description: 'Absolute path to a single .json/.bbmodel or an unpacked/ZIP resource pack.' },
        output: { type: 'string', description: 'New output directory. It must not already exist. Receives <name>.mimodel, <name>.png and b2m_report.json.' },
        texture: { type: 'string', description: 'Original PNG to sample. Recommended for a standalone JSON, and required when automatic texture matching cannot identify one.' },
        name: { type: 'string', description: 'Output model/file base name. Defaults to source JSON/BBModel stem or output directory name.' },
        index: { type: 'integer', description: 'Zero-based model index when the source contains multiple geometries. Defaults to 0.' },
      },
    },
    output: { schema: { type: 'object', additionalProperties: true }, render: text },
    isConcurrencySafe: () => false,
    timeoutMs: 300000,
    async execute(args, exec) {
      if (!args || typeof args.source !== 'string' || typeof args.output !== 'string') throw new Error('source and output are required strings');
      if (!resolve(args.output)) throw new Error('Output must be a non-empty path');
      const python = await getPython(config);
      const commandArgs = ['convert', '--source', args.source, '--output', args.output];
      if (args.texture) commandArgs.push('--texture', args.texture);
      if (args.name) commandArgs.push('--name', args.name);
      if (Number.isInteger(args.index)) commandArgs.push('--index', String(args.index));
      return run(python, pythonArgs(python, commandArgs), { signal: exec.signal });
    },
  });
}
