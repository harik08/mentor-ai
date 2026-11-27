import React, { useState } from 'react';
import { useSettings } from '../../../hooks/useSettings';
import type { AccentColor, DensityMode, ThemeMode } from '../../../context/SettingsContext';
import { SectionHeader } from '../SectionHeader';
import { Field } from '../../ui/Field';
import { Switch } from '../../ui/Switch';
import { SegmentedControl } from '../../ui/SegmentedControl';
import { ConfirmDialog } from '../../layout/ConfirmDialog';

export interface GeneralSectionProps {
  onNotify?: (msg: { title: string; desc: string; type: 'success' | 'error' | 'info' }) => void;
  onClearAllChats?: () => void;
}

const ACCENT_OPTIONS: { id: AccentColor; name: string }[] = [
  { id: 'purple', name: 'Purple' },
  { id: 'blue', name: 'Blue' },
  { id: 'emerald', name: 'Emerald' },
  { id: 'amber', name: 'Amber' },
  { id: 'rose', name: 'Rose' },
];

export const GeneralSection: React.FC<GeneralSectionProps> = ({
  onNotify,
  onClearAllChats,
}) => {
  const {
    theme,
    accent,
    density,
    sendOnEnter,
    setTheme,
    setAccent,
    setDensity,
    setSendOnEnter,
  } = useSettings();

  const [showDeleteConfirm, setShowDeleteConfirm] = useState(false);

  return (
    <div className="settings-section-pane">
      <SectionHeader title="General Preferences" description="Appearance, density, and chat behaviour." />

      {/* Theme */}
      <Field label="Color Theme" description="Select your preferred application appearance.">
        <SegmentedControl<ThemeMode>
          value={theme}
          onChange={setTheme}
          options={[
            { value: 'dark', label: 'Dark' },
            { value: 'light', label: 'Light' },
            { value: 'system', label: 'System' },
          ]}
        />
      </Field>

      {/* Accent Color */}
      <Field label="Accent Color" description="Customize primary highlights and action colors.">
        <div className="accent-swatches-row">
          {ACCENT_OPTIONS.map((opt) => (
            <button
              key={opt.id}
              type="button"
              className={`accent-swatch-btn is-${opt.id} ${accent === opt.id ? 'is-selected' : ''}`}
              onClick={() => setAccent(opt.id)}
              aria-label={`Select ${opt.name} accent`}
              aria-pressed={accent === opt.id}
              title={opt.name}
            />
          ))}
          <span className="accent-current">{ACCENT_OPTIONS.find((opt) => opt.id === accent)?.name}</span>
        </div>
      </Field>

      {/* Density */}
      <Field label="Layout Density" description="Adjust spacing and sizing across message feeds.">
        <SegmentedControl<DensityMode>
          value={density}
          onChange={setDensity}
          options={[
            { value: 'comfortable', label: 'Comfortable' },
            { value: 'compact', label: 'Compact' },
          ]}
        />
      </Field>

      {/* Send on Enter */}
      <Field
        label="Send with Enter"
        description="Press Enter to send message, Shift+Enter for newline. When off, use Ctrl+Enter to send."
      >
        <Switch
          checked={sendOnEnter}
          onChange={setSendOnEnter}
          aria-label="Send with Enter toggle"
        />
      </Field>

      {/* Show Thoughts by Default */}

      {/* Chat History Management */}
      <div className="settings-danger-zone">
        <h4 className="settings-danger-title">
          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
            <path d="M10.3 3.9 1.8 18a2 2 0 0 0 1.7 3h17a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0z" />
            <line x1="12" y1="9" x2="12" y2="13" />
            <line x1="12" y1="17" x2="12.01" y2="17" />
          </svg>
          Data Management
        </h4>

        <div className="settings-danger-row">
          <div>
            <div className="settings-field-label text-danger">Delete All Conversations</div>
            <p className="settings-field-desc">Permanently remove all chat sessions and history from this device.</p>
          </div>
          <button
            className="btn-danger btn--sm"
            onClick={() => setShowDeleteConfirm(true)}
          >
            Delete All
          </button>
        </div>
      </div>

      <ConfirmDialog
        isOpen={showDeleteConfirm}
        title="Delete All Conversations?"
        message="This action will permanently delete all conversation threads and cannot be undone."
        confirmLabel="Yes, Delete All"
        isDanger={true}
        onCancel={() => setShowDeleteConfirm(false)}
        onConfirm={() => {
          setShowDeleteConfirm(false);
          onClearAllChats?.();
          onNotify?.({ title: 'Chats Cleared', desc: 'All conversations deleted.', type: 'info' });
        }}
      />
    </div>
  );
};
