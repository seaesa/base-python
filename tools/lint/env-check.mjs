#!/usr/bin/env node
// Every environment variable is declared once in the app's env schema and documented in its
// .env.example, and nothing else. Identical in both repos.
//   node tools/lint/env-check.mjs
//
// env.config.json: { apps: [{ name, example, schemas: [{ file, kind }], extra: { KEY: why } }] }
//   kind "zod":      keys written as `KEY:` (z.object, createEnv client/server/runtimeEnv)
//   kind "reads":    keys read as process.env.KEY or someEnv('KEY') (app.config.ts, next.config.ts)
//   kind "pydantic": fields of `class Settings(BaseSettings)`, upper-cased
//   extra:           keys used outside the app code (Docker, CI, build tools), with the reason.
// platform: keys set by the platform (CI, NODE_ENV): neither required nor flagged in examples.
// Reading process.env anywhere else is already an oxlint error (node/no-process-env) and
// os.environ a ruff error (TID251), so the schema is the complete list.
import { existsSync, readFileSync } from 'node:fs';
import { resolve } from 'node:path';

const root = resolve(import.meta.dirname, '../..');
const read = (file) => readFileSync(resolve(root, file), 'utf8');
const config = JSON.parse(read('env.config.json'));

const KEY = '[A-Z][A-Z0-9_]*';
const extractors = {
  zod: (text) => [...text.matchAll(new RegExp(`^\\s+(${KEY})\\s*:`, 'gm'))].map((m) => m[1]),
  reads: (text) =>
    [
      ...text.matchAll(
        new RegExp(`process\\.env(?:\\.(${KEY})|\\[['"](${KEY})['"]\\])|\\w*[Ee]nv\\(['"](${KEY})['"]\\)`, 'g'),
      ),
    ].map((m) => m[1] ?? m[2] ?? m[3]),
  pydantic: (text) => {
    const body = /^class Settings\(BaseSettings\):\n((?:[ \t]+.*\n|\n)*)/m.exec(text)?.[1] ?? '';
    return [...body.matchAll(/^ {4}([a-z][a-z0-9_]*)\s*:/gm)]
      .map((m) => m[1].toUpperCase())
      .filter((key) => key !== 'MODEL_CONFIG');
  },
};

// `KEY=value` and commented-out `# KEY=example` both count as documented.
const documented = (text) => new Set([...text.matchAll(new RegExp(`^#?\\s*(${KEY})=`, 'gm'))].map((m) => m[1]));

const platform = new Set(config.platform ?? []);
const problems = [];
for (const app of config.apps) {
  if (!existsSync(resolve(root, app.example))) {
    problems.push(`${app.name}: ${app.example} is missing`);
    continue;
  }
  const declared = new Map();
  for (const schema of app.schemas) {
    const keys = extractors[schema.kind](read(schema.file)).filter((key) => !platform.has(key));
    for (const key of keys) declared.set(key, schema.file);
  }
  const extra = app.extra ?? {};
  const example = documented(read(app.example));
  for (const [key, file] of declared) {
    if (!example.has(key)) problems.push(`${app.name}: ${key} (from ${file}) is not in ${app.example}`);
  }
  for (const key of Object.keys(extra)) {
    if (declared.has(key)) problems.push(`${app.name}: ${key} is in the schema; remove it from extra`);
  }
  for (const key of example) {
    if (!declared.has(key) && !(key in extra) && !platform.has(key)) {
      problems.push(
        `${app.name}: ${key} is in ${app.example} but no code reads it. Add it to the env schema, or to extra in env.config.json with the reason`,
      );
    }
  }
}

if (problems.length > 0) {
  const list = problems.map((problem) => `  - ${problem}`).join('\n');
  console.error(`Environment variables (env.config.json):\n${list}`);
  process.exit(1);
}
console.log(`Env OK (${config.apps.length} apps).`);
