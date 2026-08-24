import { describe, it, expect } from 'vitest';
import * as fs from 'fs';
import * as path from 'path';

describe('Phase F3 — No Inline Styles & No Hardcoded Hex Guardrail', () => {
  const srcDir = path.resolve(__dirname, '..');

  function getTsxFiles(dir: string): string[] {
    const results: string[] = [];
    const entries = fs.readdirSync(dir, { withFileTypes: true });

    for (const entry of entries) {
      const fullPath = path.join(dir, entry.name);
      if (entry.isDirectory()) {
        if (entry.name !== '__tests__') {
          results.push(...getTsxFiles(fullPath));
        }
      } else if (entry.isFile() && entry.name.endsWith('.tsx')) {
        results.push(fullPath);
      }
    }
    return results;
  }

  const tsxFiles = getTsxFiles(srcDir);

  it('test_zero_hex_literals_in_tsx: no literal hex colors exist in any .tsx component', () => {
    const hexRegex = /#[0-9a-fA-F]{3,8}\b/g;
    const violations: { file: string; match: string; line: number }[] = [];

    for (const file of tsxFiles) {
      const content = fs.readFileSync(file, 'utf-8');
      const lines = content.split('\n');

      lines.forEach((lineText, idx) => {
        // Skip comments if any
        const trimmed = lineText.trim();
        if (trimmed.startsWith('//') || trimmed.startsWith('/*')) return;

        const matches = lineText.match(hexRegex);
        if (matches) {
          matches.forEach((m) => {
            violations.push({
              file: path.relative(srcDir, file),
              match: m,
              line: idx + 1,
            });
          });
        }
      });
    }

    expect(
      violations,
      `Found hardcoded hex literals in TSX files:\n${violations
        .map((v) => `  ${v.file}:${v.line} -> ${v.match}`)
        .join('\n')}`
    ).toHaveLength(0);
  });

  it('test_inline_style_count_within_budget: total style={{ count across .tsx files is <= 8', () => {
    let totalStyleCount = 0;
    const breakdown: { file: string; count: number }[] = [];

    for (const file of tsxFiles) {
      const content = fs.readFileSync(file, 'utf-8');
      const matches = content.match(/style=\{\{/g);
      if (matches) {
        totalStyleCount += matches.length;
        breakdown.push({
          file: path.relative(srcDir, file),
          count: matches.length,
        });
      }
    }

    expect(
      totalStyleCount,
      `Total inline styles is ${totalStyleCount}, expected <= 8. Breakdown:\n${breakdown
        .map((b) => `  ${b.file}: ${b.count}`)
        .join('\n')}`
    ).toBeLessThanOrEqual(8);
  });

  it('test_no_inline_style_hover_handlers: no onMouseOver/onMouseOut style swaps in TSX', () => {
    for (const file of tsxFiles) {
      const content = fs.readFileSync(file, 'utf-8');
      expect(content).not.toMatch(/onMouseOver=\{.*style\./);
      expect(content).not.toMatch(/onMouseOut=\{.*style\./);
    }
  });
});
