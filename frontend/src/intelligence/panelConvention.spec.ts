import { readdirSync, readFileSync } from 'node:fs'
import { join, relative } from 'node:path'
import { describe, expect, it } from 'vitest'

/**
 * Regression guard for what the L5 spec does not cover: a card has one padding recipe
 * (`p-4 md:p-6`), and every <List> is named for a screen reader.
 */
const ROOT = join(process.cwd(), 'src/intelligence')
const walk = (dir: string): string[] =>
  readdirSync(dir, { withFileTypes: true }).flatMap((e) =>
    e.isDirectory() ? walk(join(dir, e.name)) : e.name.endsWith('.vue') ? [join(dir, e.name)] : [],
  )
const files = walk(ROOT)

describe('panel and list conventions', () => {
  it.each(files.map((f) => [relative(ROOT, f), f]))('%s: no bg-card with p-5 or a bare p-6', (_rel, file) => {
    const bad = readFileSync(file as string, 'utf8')
      .split('\n')
      .map((line, i) => ({ line, n: i + 1 }))
      .filter(({ line }) => /\bbg-card\b/.test(line) && /(^|[\s"'`])p-(5|6)(?=[\s"'`])/.test(line) && !/md:p-6/.test(line))
    expect(bad.map((b) => `${b.n}: ${b.line.trim()}`)).toEqual([])
  })

  it.each(files.map((f) => [relative(ROOT, f), f]))('%s: every <List> has an accessible name', (_rel, file) => {
    const src = readFileSync(file as string, 'utf8')
    // From each `<List` to the next list-family tag: that span is the opening tag, whatever `>` it holds.
    const unnamed = [...src.matchAll(/<List(?=[\s>])/g)]
      .map((m) => src.slice(m.index, src.indexOf('<List', m.index! + 5)))
      .map((span) => span.slice(0, span.search(/<List(Header|Rows|Row|Cell)/) + 1 || undefined))
      .filter((span) => !/aria-label|aria-labelledby/.test(span))
    expect(unnamed).toEqual([])
  })
})
