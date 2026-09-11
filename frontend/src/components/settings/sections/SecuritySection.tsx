import React, { useState } from 'react';
import { useSettings } from '../../../hooks/useSettings';
import { Field } from '../../ui/Field';
import { Switch } from '../../ui/Switch';

export interface SecuritySectionProps {
  onLockNow: () => void;
  onNotify?: (msg: { title: string; desc: string; type: 'success' | 'error' | 'info' }) => void;
}

export const SecuritySection: React.FC<SecuritySectionProps> = ({
  onLockNow,
  onNotify,
}) => {
  const {
    passcodeEnabled,
    passcode,
    setPasscodeEnabled,
    setPasscode,
  } = useSettings();

  const [isChangingPasscode, setIsChangingPasscode] = useState(false);
  const [currentInput, setCurrentInput] = useState('');
  const [newInput, setNewInput] = useState('');
  const [confirmInput, setConfirmInput] = useState('');
  const [errorMsg, setErrorMsg] = useState('');

  const handleChangePasscode = () => {
    setErrorMsg('');
    if (currentInput !== passcode) {
      setErrorMsg('Current passcode is incorrect.');
      return;
    }
    if (newInput.length !== 4 || !/^\d{4}$/.test(newInput)) {
      setErrorMsg('New passcode must be exactly 4 digits.');
      return;
    }
    if (newInput !== confirmInput) {
      setErrorMsg('New passcodes do not match.');
      return;
    }

    setPasscode(newInput);
    setIsChangingPasscode(false);
    setCurrentInput('');
    setNewInput('');
    setConfirmInput('');
    onNotify?.({ title: 'Passcode Changed', desc: 'Convenience lock passcode updated.', type: 'success' });
  };

  const handleLogout = () => {
    localStorage.removeItem('mentor_authenticated');
    localStorage.removeItem('mentor_sessions');
    localStorage.removeItem('mentor_current_session');
    onLockNow();
  };

  return (
    <div className="settings-section-pane">
      <h3 className="settings-section-title">Security & Access</h3>
      <p className="settings-section-subtitle">App lock and passcode.</p>

      {/* App Lock Switch */}
      <Field
        label="App Lock (Passcode)"
        description="Require a 4-digit PIN before accessing mentoring logs and chat history on this device."
      >
        <Switch
          checked={passcodeEnabled}
          onChange={setPasscodeEnabled}
          aria-label="App lock passcode toggle"
        />
      </Field>

      {/* Change Passcode */}
      {passcodeEnabled && (
        <div className="settings-passcode-box">
          <div className="memory-category-header">
            <div>
              <h4 className="memory-category-title">Passcode Configuration</h4>
              <p className="text-muted text-xs">
                {isChangingPasscode ? 'Enter current and new 4-digit passcode.' : 'Manage your device lock PIN.'}
              </p>
            </div>
            <button
              className="btn-secondary btn--sm"
              onClick={() => {
                setIsChangingPasscode(!isChangingPasscode);
                setErrorMsg('');
              }}
            >
              {isChangingPasscode ? 'Cancel' : 'Change PIN'}
            </button>
          </div>

          {isChangingPasscode && (
            <div className="passcode-change-form">
              {errorMsg && <p className="text-danger text-xs mb-2">{errorMsg}</p>}
              <div className="passcode-inputs-grid">
                <div>
                  <label className="settings-field-label text-xs">Current PIN</label>
                  <input
                    type="password"
                    maxLength={4}
                    className="settings-input"
                    value={currentInput}
                    onChange={(e) => setCurrentInput(e.target.value)}
                    placeholder="••••"
                  />
                </div>
                <div>
                  <label className="settings-field-label text-xs">New PIN</label>
                  <input
                    type="password"
                    maxLength={4}
                    className="settings-input"
                    value={newInput}
                    onChange={(e) => setNewInput(e.target.value)}
                    placeholder="••••"
                  />
                </div>
                <div>
                  <label className="settings-field-label text-xs">Confirm New PIN</label>
                  <input
                    type="password"
                    maxLength={4}
                    className="settings-input"
                    value={confirmInput}
                    onChange={(e) => setConfirmInput(e.target.value)}
                    placeholder="••••"
                  />
                </div>
              </div>
              <div className="mt-2">
                <button className="btn-primary btn--sm" onClick={handleChangePasscode}>
                  Update PIN
                </button>
              </div>
            </div>
          )}
        </div>
      )}

      {/* Immediate Lock & Session Exit */}
      <div className="settings-danger-zone">
        <h4 className="settings-subheading">Device Actions</h4>

        <div className="settings-danger-row">
          <div>
            <div className="settings-field-label">Lock Session Now</div>
            <p className="settings-field-desc">Instantly lock the interface requiring passcode reentry.</p>
          </div>
          <button className="btn-secondary btn--sm" onClick={onLockNow}>
            Lock Now
          </button>
        </div>

        <div className="settings-danger-row">
          <div>
            <div className="settings-field-label text-danger">Log Out of Device</div>
            <p className="settings-field-desc">Clear authentication token and reset active session on this device.</p>
          </div>
          <button className="btn-danger btn--sm" onClick={handleLogout}>
            Log Out
          </button>
        </div>
      </div>
    </div>
  );
};
