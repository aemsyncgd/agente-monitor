/**
 * Verifica la autorización de pantallas TV por token de sala (spec §9) sin
 * dependencias nuevas: strip-types nativo de Node sobre copias temporales.
 * `permissions.ts` importa `env` (copiado tal cual: no tiene imports y usa
 * defaults cuando `import.meta.env` no existe) y `./session` (stub: la
 * función bajo prueba no lo usa).
 */
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { execFileSync } from 'node:child_process';
import { join } from 'node:path';

const tmpDir = '/tmp/opencode';
mkdirSync(tmpDir, { recursive: true });

/** Copia un módulo eliminando los `import type ... from '$lib/...'` y
 *  reescribiendo los imports de valor según la tabla `extra`. */
function prep(file, extra = []) {
  const source = readFileSync(new URL(file, import.meta.url), 'utf8');
  let out = source.replace(/^import type [^\n]* from '\$lib\/[^']+';[ \t]*\r?\n/gm, '');
  for (const [pattern, replacement] of extra) out = out.replace(pattern, replacement);
  if (out.includes('$lib') || /\$app\//.test(out)) {
    throw new Error(`Referencia sin resolver tras la preparación de ${file}`);
  }
  return out;
}

const envSource = prep('../src/lib/config/env.ts');
writeFileSync(join(tmpDir, 'agente-monitor-tv-env.ts'), `${envSource}\n`);

const sessionStub = 'export function hasTvAccess(): boolean { return false; }\n';
writeFileSync(join(tmpDir, 'agente-monitor-tv-session-stub.ts'), sessionStub);

const permissionsSource = prep('../src/lib/auth/permissions.ts', [
  [/from '\$lib\/config\/env'/g, "from './agente-monitor-tv-env.ts'"],
  [/from '\.\/session'/g, "from './agente-monitor-tv-session-stub.ts'"]
]);

const checks = [
  'const failures = [];',
  "function check(name, ok) { console.log((ok ? 'PASS ' : 'FAIL ') + name); if (!ok) failures.push(name); }",
  "const tokens = [{ id: 't1', label: 'Sala 1', tokenPrefix: 'tv_abc', view: 'backbone', revoked: false }];",
  "check('token con view backbone autoriza /tv/s/backbone', typeof canAccessTvScreen === 'function' && canAccessTvScreen('tv_abc...', tokens, 'backbone') === true);",
  "check('el mismo token NO autoriza /tv/s/olts', canAccessTvScreen('tv_abc...', tokens, 'olts') === false);",
  "check('view all autoriza pantallas nuevas', canAccessTvScreen('tv_xyz...', [{ id: 't2', label: 'Todas', tokenPrefix: 'tv_xyz', view: 'all', revoked: false }], 'pantalla-nueva') === true);",
  "check('sin token en modo real deniega', canAccessTvScreen(null, tokens, 'backbone') === false);",
  "check('token revocado deniega', canAccessTvScreen('tv_abc...', [{ id: 't3', label: 'Revocado', tokenPrefix: 'tv_abc', view: 'all', revoked: true }], 'backbone') === false);",
  "check('prefijo distinto deniega', canAccessTvScreen('tv_otro...', tokens, 'backbone') === false);",
  "if (failures.length) { console.error('Fallos: ' + failures.join(', ')); process.exit(1); }",
  "console.log('Autorizacion de pantallas TV por token OK');"
].join('\n');

const target = join(tmpDir, 'agente-monitor-check-tv-token.ts');
writeFileSync(target, `${permissionsSource}\n${checks}\n`);
try {
  process.stdout.write(execFileSync(process.execPath, ['--experimental-strip-types', target], { encoding: 'utf8' }));
} catch (error) {
  process.stderr.write(`${error.stdout || ''}${error.stderr || ''}`);
  process.exit(1);
}
