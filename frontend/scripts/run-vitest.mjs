/**
 * Starts Vitest from the canonical Windows path.
 *
 * Vitest 5.1 fails to start ("failed to find the current suite") when the shell's working
 * directory spells the drive letter in lower case (c:\ instead of C:\), which VS Code
 * terminals often do. Launching it from the canonical spelling avoids the problem.
 * Use `npm test` instead of calling `npx vitest` directly.
 */
import { spawnSync } from 'node:child_process'
import { realpathSync } from 'node:fs'
import { createRequire } from 'node:module'
import path from 'node:path'

const cwd = realpathSync.native(process.cwd())
const require = createRequire(path.join(cwd, 'package.json'))
const entry = path.join(path.dirname(require.resolve('vitest/package.json')), 'vitest.mjs')

const { status } = spawnSync(process.execPath, [entry, ...process.argv.slice(2)], {
  cwd,
  stdio: 'inherit',
})
process.exit(status ?? 1)
