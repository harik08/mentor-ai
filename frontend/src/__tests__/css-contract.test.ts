import { describe, it, expect } from 'vitest';
import * as fs from 'fs';
import * as path from 'path';

describe('CSS Contract Guardrail', () => {
  it('ensures .modal-backdrop-scrim and .modal-container rules exist with required positioning', () => {
    const modalCssPath = path.resolve(__dirname, '../styles/modal.css');
    const modalCss = fs.readFileSync(modalCssPath, 'utf-8');

    expect(modalCss).toContain('.modal-backdrop-scrim');
    expect(modalCss).toContain('position: fixed');
    expect(modalCss).toContain('z-index: var(--z-modal)');

    expect(modalCss).toContain('.modal-container');
    expect(modalCss).toContain('.modal--sm');
    expect(modalCss).toContain('.modal--md');
    expect(modalCss).toContain('.modal--lg');
    expect(modalCss).toContain('.modal--full');
  });

  it('ensures all Focus Profile / LifeAuditWizard classes are declared in stylesheets', () => {
    const modalCssPath = path.resolve(__dirname, '../styles/modal.css');
    const modalCss = fs.readFileSync(modalCssPath, 'utf-8');

    const expectedClasses = [
      '.audit-time-row',
      '.time-field',
      '.hours-lost-slider',
      '.goals-inputs',
      '.goal-input-field',
      '.friction-options-list',
      '.friction-option-item',
      '.friction-radio-dot',
      '.audit-footer-left',
      '.audit-footer-right',
      '.tab-label',
      '.audit-error-banner'
    ];

    for (const cls of expectedClasses) {
      expect(modalCss).toContain(cls);
    }
  });
});
