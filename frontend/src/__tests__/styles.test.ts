import { describe, it, expect } from 'vitest';
import * as fs from 'fs';
import * as path from 'path';

describe('Phase F2 — CSS De-monolith & Import Manifest', () => {
  const indexCssPath = path.resolve(__dirname, '../index.css');
  const stylesDir = path.resolve(__dirname, '../styles');

  it('test_index_css_is_import_manifest_only: contains only @import, comments, and blank lines', () => {
    const content = fs.readFileSync(indexCssPath, 'utf-8');
    const lines = content.split('\n');

    let inCommentBlock = false;
    for (let i = 0; i < lines.length; i++) {
      const line = lines[i].trim();

      if (!line) continue; // blank line

      if (line.startsWith('/*') && line.endsWith('*/')) continue; // single-line comment
      if (line.startsWith('/*')) {
        inCommentBlock = true;
        continue;
      }
      if (inCommentBlock) {
        if (line.endsWith('*/')) {
          inCommentBlock = false;
        }
        continue;
      }

      // Must be an @import or @charset statement
      expect(line.startsWith('@import') || line.startsWith('@charset')).toBe(true);
    }
  });

  it('test_all_imported_partials_exist: all relative @imports in index.css exist on disk', () => {
    const content = fs.readFileSync(indexCssPath, 'utf-8');
    const importRegex = /@import\s+['"](\.\/styles\/[^'"]+)['"]/g;
    let match: RegExpExecArray | null;
    let count = 0;

    while ((match = importRegex.exec(content)) !== null) {
      const relativePath = match[1];
      const absolutePath = path.resolve(path.dirname(indexCssPath), relativePath);
      expect(fs.existsSync(absolutePath), `File ${relativePath} should exist`).toBe(true);
      count++;
    }

    expect(count).toBeGreaterThanOrEqual(15);
  });

  it('test_no_partial_exceeds_600_lines: every file in src/styles/ is <= 600 lines', () => {
    const files = fs.readdirSync(stylesDir).filter((f) => f.endsWith('.css'));
    expect(files.length).toBeGreaterThanOrEqual(15);

    for (const file of files) {
      const filePath = path.join(stylesDir, file);
      const content = fs.readFileSync(filePath, 'utf-8');
      const lines = content.split('\n').length;
      expect(lines, `${file} has ${lines} lines, expected <= 600`).toBeLessThanOrEqual(600);
    }
  });

  it('test_legacy_css_files_deleted: App.css and Calendar.css are deleted', () => {
    const appCss = path.resolve(__dirname, '../App.css');
    const calendarCss = path.resolve(__dirname, '../components/Calendar.css');

    expect(fs.existsSync(appCss)).toBe(false);
    expect(fs.existsSync(calendarCss)).toBe(false);
  });
});
