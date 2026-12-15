#!/usr/bin/env node
import { spawnSync } from 'child_process'

const knownVitestFlags = ['--watchAll', '--watch', '--watchAll=false', '--watchAll=true']
const args = process.argv.slice(2).filter((a) => !knownVitestFlags.some((f) => a.startsWith(f.split('=')[0])))

const result = spawnSync('vitest', ['run', ...args], {
  stdio: 'inherit',
  shell: false,
})
process.exit(result.status ?? 1)
